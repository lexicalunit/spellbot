terraform {
  required_version = ">= 1.11.4"

  required_providers {
    datadog = {
      source  = "DataDog/datadog"
      version = "~> 4.5"
    }
  }
  backend "s3" {
    bucket = "spellbot-terraform-state"
    key    = "spellbot-o11y"
    region = "us-east-2"
  }
}

provider "datadog" {
  api_key = var.datadog_api_key
  app_key = var.datadog_app_key
}

# SpellBot Alerts
resource "datadog_monitor" "spellbot_tasks_not_running" {
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 1
  }
  name    = "SpellBot: Tasks are not running"
  tags    = ["service:spellbot", "env:prod"]
  type    = "log alert"
  query   = <<-EOT
    logs("environment:prod "starting task expire_inactive_games"").index("*").rollup("count").last("2h") < 1
  EOT
  message = <<-EOT
    {{#is_alert}}
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "spellbot_application_error" {
  enable_logs_sample     = true
  groupby_simple_monitor = false
  on_missing_data        = "default"
  require_full_window    = false
  monitor_thresholds {
    critical = 0
  }
  name = "SpellBot: Application error: {{log.message}}"
  type = "log alert"
  tags = ["service:spellbot", "env:prod"]
  # Any one error alerts: a log at error level (our JSON logs, gunicorn's included), or a
  # Python traceback that arrives as plain text at info (from anything not logging JSON).
  # Failures of outside services are left to their own monitors below, so an outage alerts
  # once rather than for every failed request.
  query   = <<-EOT
    logs("environment:prod -@aws.awslogs.logStream:datadog/datadog-agent/* -@integration:* (status:error OR (status:info \"Traceback (most recent call last)\"))").index("*").rollup("count").last("5m") > 0
  EOT
  message = <<-EOT
    {{#is_alert}}
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# One monitor per outside service, matching SpellBot's `Integration` enum (a test checks
# they agree). Failure logs carry `@integration:<name>`. A service is failing while more
# than its tolerated number of failures fall in the window, which re-alerts every two hours,
# and recovers once a whole window passes without one. Each window must outlast the gap
# between calls to that service: Patreon is only synced hourly, so a shorter window would
# recover between syncs.
locals {
  integration_failure_windows = {
    "Castlog"        = "30m"
    "Convoke"        = "60m"
    "EDHLab"         = "30m"
    "EDHPlay"        = "30m"
    "Girudo"         = "30m"
    "Patreon"        = "90m"
    "Playgroup Live" = "30m"
  }

  # Failures a service may have in its window without alerting; any service not listed
  # tolerates none. Castlog and Convoke each drop a lone request every few days, every retry
  # timing out at once, with nothing failing around it. Those cost one link or report, not an
  # outage, so it takes several together to alert. Convoke's wider window keeps a quiet-hours
  # outage, with only a few games starting, from slipping under the bar.
  integration_failure_tolerance = {
    "Castlog" = 2
    "Convoke" = 2
  }
}

resource "datadog_monitor" "spellbot_integration_failing" {
  for_each = local.integration_failure_windows

  enable_logs_sample  = true
  on_missing_data     = "default"
  require_full_window = false
  renotify_interval   = 120
  renotify_statuses   = ["alert"]
  monitor_thresholds {
    critical = lookup(local.integration_failure_tolerance, each.key, 0)
  }
  name    = "SpellBot: ${each.key} requests are failing"
  type    = "log alert"
  tags    = ["service:spellbot", "env:prod"]
  query   = <<-EOT
    logs("environment:prod status:error @integration:\"${each.key}\"").index("*").rollup("count").last("${each.value}") > ${lookup(local.integration_failure_tolerance, each.key, 0)}
  EOT
  message = <<-EOT
    {{#is_alert}}
    Requests to ${each.key} are failing: {{value}} failures in the last ${each.value}.
    @${var.alert_email}
    {{/is_alert}}
    {{#is_recovery}}
    Requests to ${each.key} have stopped failing.
    @${var.alert_email}
    {{/is_recovery}}
  EOT
}

resource "datadog_monitor" "spellbot_no_data_prod" {
  require_full_window = false
  monitor_thresholds {
    critical = 0
  }
  name    = "SpellBot: No data for postgres on env:prod"
  type    = "query alert"
  tags    = ["service:postgres", "env:prod"]
  query   = <<-EOT
    sum(last_15m):sum:trace.postgres.query.hits{env:prod,service:postgres,span.kind:client}.as_rate() <= 0
  EOT
  message = <<-EOT
    {{#is_alert}}
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "SpellBot_SpellTable_create_game_issues" {
  include_tags        = false
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 8000000000
  }
  name    = "SpellBot: SpellTable create game issues"
  type    = "trace-analytics alert"
  tags    = ["env:prod", "service:spellbot"]
  query   = <<-EOT
    trace-analytics("env:prod service:spellbot operation_name:spellbot.client.create_game_link @link_service:SPELLTABLE").index("trace-search", "djm-search").rollup("avg", "@duration").last("5m") > 8000000000
  EOT
  message = <<-EOT
    {{#is_alert}}
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# Counts reported failures, not error spans. `spellbot.error.reported` is set once
# per trace by `add_span_error`, so the count here is a count of real failures.
resource "datadog_monitor" "spellbot_apm_trace_errors" {
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 1
  }
  name    = "SpellBot: APM Trace Errors"
  type    = "trace-analytics alert"
  tags    = ["env:prod", "service:spellbot"]
  query   = <<-EOT
    trace-analytics("env:prod service:spellbot -status:ok @spellbot.error.reported:true -(@http.status_code:(502 OR 503 OR 504 OR 522) AND @peer.hostname:(*discord.com OR *discord.gg))").index("trace-search", "djm-search").rollup("count").last("5m") > 1
  EOT
  message = <<-EOT
    {{#is_alert}}
    SpellBot is experiencing an elevated number of APM trace errors in the last 5 minutes.

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "spellbot_discord_server_errors" {
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    warning  = 10
    critical = 50
  }
  name    = "SpellBot: Discord Server Errors (503)"
  type    = "trace-analytics alert"
  tags    = ["env:prod", "service:spellbot"]
  query   = <<-EOT
    trace-analytics("env:prod service:spellbot @warning.type:discord_server_error").rollup("count").last("5m") > 50
  EOT
  message = <<-EOT
    {{#is_warning}}
    SpellBot is experiencing Discord server errors (503s). This indicates Discord API instability.
    Count: {{value}} errors in the last 5 minutes.

    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    SpellBot is experiencing a HIGH number of Discord server errors (503s). Discord API may be having an outage.
    Count: {{value}} errors in the last 5 minutes.

    Check Discord status: https://discordstatus.com/

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# Rate limiting, watched by volume rather than by individual failures.
#
# A stray 429 is noise: Discord throttles a bucket, discord.py backs off, the call lands.
# What matters is a sustained rate, which is how SpellBot's historical rate limit troubles
# showed up, so each of these alerts on how many happen in five minutes, not on any one.
#
# Baselines from 15 days of production: every one of these sits at zero except during a real
# incident, so the warning thresholds are set just above nothing rather than off a busy norm.

# discord.py's own rate limiter reporting that it had to back off. This fires before any
# exception reaches SpellBot, since discord.py absorbs most bucket limits by retrying, and is
# the earliest sign the bot is pushing a Discord bucket too hard. On 2026-09-16 it logged 50
# of these in 14 minutes while only 9 surfaced as errors.
resource "datadog_monitor" "spellbot_discord_rate_limited_bot" {
  enable_logs_sample  = true
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    warning  = 10
    critical = 30
  }
  name    = "SpellBot: Discord Rate Limiting (bot)"
  type    = "log alert"
  tags    = ["env:prod", "service:spellbot"]
  query   = <<-EOT
    logs("environment:prod @name:discord.webhook.async_ \"rate limited\"").index("*").rollup("count").last("5m") > 30
  EOT
  message = <<-EOT
    {{#is_warning}}
    discord.py is backing off from Discord rate limits on webhook/interaction routes.
    Count: {{value}} in the last 5 minutes. Normally this is zero.

    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    SpellBot is being rate limited HARD by Discord on webhook/interaction routes.
    Count: {{value}} in the last 5 minutes.

    Sustained rate limiting counts toward Discord's invalid request limit for the whole bot
    token, which ends in a Cloudflare ban, so treat this as urgent rather than transient.

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# 429s from the REST calls the web app makes to Discord directly with httpx. These bypass
# discord.py and so get none of its bucket tracking or backoff, but they use the same bot
# token, which means they spend the same rate limit budget the bot depends on.
resource "datadog_monitor" "spellbot_discord_rate_limited_rest" {
  enable_logs_sample  = true
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    warning  = 10
    critical = 50
  }
  name    = "SpellBot: Discord Rate Limiting (direct REST)"
  type    = "log alert"
  tags    = ["env:prod", "service:spellbot"]
  query   = <<-EOT
    logs("environment:prod \"discord.com\" \"429 Too Many Requests\"").index("*").rollup("count").last("5m") > 50
  EOT
  message = <<-EOT
    {{#is_warning}}
    SpellBot's direct Discord REST calls are being rate limited.
    Count: {{value}} in the last 5 minutes. Normally this is zero.

    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    SpellBot's direct Discord REST calls are being rate limited HEAVILY.
    Count: {{value}} in the last 5 minutes.

    These calls share the bot token, so they spend the bot's rate limit budget and count
    toward Discord's invalid request limit. Look for a loop calling Discord per user.

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# Discord's transport errors, which the APM error monitor deliberately ignores because a lone
# gateway reconnect is routine. Ignoring them individually is only safe if a storm of them
# still says something, which is what this monitor is for.
resource "datadog_monitor" "spellbot_discord_transport_errors" {
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    warning  = 15
    critical = 50
  }
  name    = "SpellBot: Discord Transport Errors (gateway/API 5xx)"
  type    = "trace-analytics alert"
  tags    = ["env:prod", "service:spellbot"]
  query   = <<-EOT
    trace-analytics("env:prod service:spellbot -status:ok @http.status_code:(502 OR 503 OR 504 OR 522) @peer.hostname:(*discord.com OR *discord.gg)").index("trace-search", "djm-search").rollup("count").last("5m") > 50
  EOT
  message = <<-EOT
    {{#is_warning}}
    SpellBot is seeing repeated Discord gateway/API transport errors.
    Count: {{value}} in the last 5 minutes.

    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    SpellBot is seeing a STORM of Discord gateway/API transport errors.
    Count: {{value}} in the last 5 minutes.

    Check Discord status: https://discordstatus.com/

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# ECS Alerts
resource "datadog_monitor" "SpellBot_ECS_Tasks_Failed_to_Start_Successfully" {
  evaluation_delay       = 900
  groupby_simple_monitor = false
  new_group_delay        = 60
  on_missing_data        = "default"
  require_full_window    = false
  monitor_thresholds {
    critical = 0
  }
  name    = "SpellBot: ECS Tasks Failed to Start Successfully"
  type    = "event-v2 alert"
  tags    = ["integration:amazon_ecs"]
  query   = <<-EOT
    events("source:amazon_ecs "unable to consistently start tasks successfully"").rollup("count").by("servicename,clustername,aws_account,region").last("5m") > 0
  EOT
  message = <<-EOT
    {{#is_alert}}
    ECS service:{{servicename.name}} (cluster:{{clustername.name}}) was unable to start successfully.

    To investigate further, view the affected service in the [ECS Explorer](/orchestration/explorer/ecsService?query=ecs_service:{{servicename.name}}+ecs_cluster:{{clustername.name}}+aws_account:{{aws_account.name}}+region:{{region.name}})

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "AWS_ECS_Memory_Reservation_Exceeds_Threshold" {
  escalation_message   = ""
  evaluation_delay     = 900
  new_group_delay      = 60
  on_missing_data      = "show_no_data"
  renotify_interval    = 1440
  renotify_occurrences = 0
  renotify_statuses    = ["alert"]
  require_full_window  = false
  monitor_thresholds {
    critical = 90
    warning  = 80
  }
  name    = "[AWS] ECS Memory Reservation Exceeds Threshold"
  type    = "query alert"
  tags    = ["integration:amazon_ecs"]
  query   = <<-EOT
    min(last_30m):sum:aws.ecs.memory_utilization{*} by {clustername,aws_account,region}.weighted() > 90
  EOT
  message = <<-EOT
    {{#is_warning}}
    Memory Reservation for ECS cluster {{clustername.name}} is approaching the threshold of {{threshold}}%

    To investigate further, view the affected cluster in the [ECS Explorer](/orchestration/explorer/ecsCluster?query=ecs_cluster:{{clustername.name}}+aws_account:{{aws_account.name}}+region:{{region.name}})

    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    Memory Reservation for ECS cluster {{clustername.name}} has exceeded the threshold of {{threshold}}%

    To investigate further, view the affected cluster in the [ECS Explorer](/orchestration/explorer/ecsCluster?query=ecs_cluster:{{clustername.name}}+aws_account:{{aws_account.name}}+region:{{region.name}})

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "ECS_Fargate_AWS_ECS_Task_CPU_utilization_is_high" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 80
  }
  name    = "[ECS Fargate] AWS ECS Task CPU utilization is high"
  type    = "query alert"
  tags    = ["integration:ecs_fargate"]
  query   = <<-EOT
    avg(last_1h):sum:aws.ecs.cpuutilization{*}.weighted() > 80
  EOT
  message = <<-EOT
    {{#is_warning}}
    AWS ECS Task {{task_arn.name}} in service {{ecs_service.name}} (cluster {{ecs_cluster.name}}) is approaching CPU Utilization threshold

    To investigate further, view the affected task in the [ECS Explorer](/orchestration/explorer/ecsTask?inspect={{task_arn.name}})

    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    AWS ECS Task {{task_arn.name}} in service {{ecs_service.name}} (cluster {{ecs_cluster.name}}) has crossed CPU Utilization threshold

    To investigate further, view the affected task in the [ECS Explorer](/orchestration/explorer/ecsTask?inspect={{task_arn.name}})

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "AWS_ECS_Running_Task_Count_differs_from_Desired_Count" {
  evaluation_delay    = 900
  new_group_delay     = 60
  require_full_window = false
  monitor_thresholds {
    critical = 1
  }
  name    = "[AWS] ECS Running Task Count differs from Desired Count"
  type    = "query alert"
  tags    = ["integration:amazon_ecs"]
  query   = <<-EOT
    min(last_1h):sum:aws.ecs.service.desired{environment:prod} by {servicename,clustername,aws_account,region} - sum:aws.ecs.service.running{environment:prod} by {servicename,clustername,aws_account,region} >= 1
  EOT
  message = <<-EOT
    {{#is_alert}}
    ECS Running Task Count is not equal to Desired Task Count for {{servicename.name}} in cluster {{clustername.name}}.

    To investigate further, view the affected service in the [ECS Explorer](/orchestration/explorer/ecsService?query=ecs_service:{{servicename.name}}+ecs_cluster:{{clustername.name}}+aws_account:{{aws_account.name}}+region:{{region.name}})

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "SpellBot_No_traces" {
  no_data_timeframe   = 10
  require_full_window = false
  monitor_thresholds {
    critical = 0
  }
  name    = "SpellBot: No traces"
  type    = "query alert"
  tags    = ["service:spellbot", "env:prod"]
  query   = <<-EOT
    sum(last_5m):sum:trace.interaction.hits{env:prod,service:spellbot,span.kind:internal}.as_rate() <= 0
  EOT
  message = <<-EOT
    {{#is_alert}}
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# RDS Database Alerts
resource "datadog_monitor" "rds_cpu_utilization" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 90
    warning  = 80
  }
  name    = "[RDS] CPU Utilization High"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.cpuutilization{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 90
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} CPU utilization is approaching {{threshold}}%.
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} CPU utilization has exceeded {{threshold}}%.
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "rds_write_latency" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 0.1
    warning  = 0.05
  }
  name    = "[RDS] Write Latency High"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.write_latency{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 0.1
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} write latency is elevated ({{value}}s).
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} write latency is critically high ({{value}}s).
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "rds_read_latency" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 0.1
    warning  = 0.05
  }
  name    = "[RDS] Read Latency High"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.read_latency{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 0.1
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} read latency is elevated ({{value}}s).
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} read latency is critically high ({{value}}s).
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# Pool limits are PER PROCESS and prod runs 1 bot + 4 gunicorn workers, so the
# ceiling is 5 * (DATABASE_POOL_SIZE + DATABASE_POOL_MAX_OVERFLOW) = 5 * 15 = 75.
# The thresholds sit deliberately above that: steady state is ~25, a full
# simultaneous burst across every pool is 75, so anything reaching 80 means either
# the pool settings were raised without accounting for the process count or
# connections are leaking. Revisit these if the worker count or pool sizes change.
resource "datadog_monitor" "rds_database_connections" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  renotify_interval   = 1440
  renotify_statuses   = ["alert"]
  monitor_thresholds {
    critical = 100
    warning  = 80
  }
  name    = "[RDS] Database Connections High"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.database_connections{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 100
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} has {{value}} database connections (approaching limit).
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} has {{value}} database connections (critically high).
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# Swap OCCUPANCY is a poor health signal: the kernel parks cold anonymous pages
# in swap to reclaim RAM for page cache and then leaves them there indefinitely,
# since a page is only faulted back in when something touches it. Occupancy
# therefore reflects paging that happened at some point in the past, not pressure
# now, and it does not fall when the pressure ends. What actually correlates with
# degraded performance is paging *activity*, so this alerts on swap GROWTH rate.
#
# Observed baseline on spellbot-aurora-one is ~0.2 MB/h with a ceiling of ~3.4 MB/h
# at 10-minute resolution, so 25/50 MB/h leaves a 7-15x margin over normal noise.
# Sustained growth at that rate means the kernel is actively evicting pages.
resource "datadog_monitor" "rds_swap_usage" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  renotify_interval   = 1440
  renotify_statuses   = ["alert"]
  monitor_thresholds {
    critical = 52428800
    warning  = 26214400
  }
  name    = "[RDS] Swap Usage Growing"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    change(avg(last_15m),last_1h):avg:aws.rds.swap_usage{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 52428800
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} swap usage grew {{value}} bytes in the last hour (25MB+/h), which suggests the kernel is evicting pages. Check [RDS] Freeable Memory Low and the database connection count.
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} swap usage grew {{value}} bytes in the last hour (50MB+/h). The instance is under active memory pressure and performance is likely degraded.
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# Backstop for the case the growth-rate monitor above cannot catch: a slow fill
# that never trips the rate threshold but still exhausts the swap device, at which
# point the kernel starts OOM-killing processes. Thresholds are a proportion of the
# 2GiB swap device on db.t4g.medium (50% warn / 75% critical) rather than absolute
# byte counts, so they stay meaningful if the instance class changes.
resource "datadog_monitor" "rds_swap_saturation" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  renotify_interval   = 1440
  renotify_statuses   = ["alert"]
  monitor_thresholds {
    critical = 1610612736
    warning  = 1073741824
  }
  name    = "[RDS] Swap Nearly Exhausted"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.swap_usage{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 1610612736
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} has used over half of its 2GiB swap device ({{value}} bytes). Not urgent on its own, but check whether it is still climbing.
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} has used 75% of its 2GiB swap device ({{value}} bytes). If swap is exhausted the kernel will begin OOM-killing processes. Scale the instance class or reduce memory demand.
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "rds_deadlocks" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 1
  }
  name    = "[RDS] Deadlocks Detected"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    sum(last_5m):sum:aws.rds.deadlocks{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 1
  EOT
  message = <<-EOT
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} has detected {{value}} deadlocks in the last 5 minutes.
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "rds_free_local_storage" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 4294967296
    warning  = 5368709120
  }
  name    = "[RDS] Free Local Storage Low"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.free_local_storage{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} < 4294967296
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} has less than 5GB of free local storage.
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} has less than 4GB of free local storage. Immediate attention required.
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "rds_dbload" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 4
    warning  = 2
  }
  name    = "[RDS] Database Load High"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.dbload{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 4
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} database load is elevated ({{value}} active sessions).
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} database load is critically high ({{value}} active sessions).
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "rds_freeable_memory" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 268435456
    warning  = 536870912
  }
  name    = "[RDS] Freeable Memory Low"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.freeable_memory{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} < 268435456
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} has less than 512MB of freeable memory.
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} has less than 256MB of freeable memory. Performance may be severely impacted.
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

resource "datadog_monitor" "rds_disk_queue_depth" {
  evaluation_delay    = 900
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 64
    warning  = 32
  }
  name    = "[RDS] Disk Queue Depth High"
  type    = "query alert"
  tags    = ["integration:amazon_rds", "env:prod"]
  query   = <<-EOT
    avg(last_15m):avg:aws.rds.disk_queue_depth{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier} > 64
  EOT
  message = <<-EOT
    {{#is_warning}}
    RDS instance {{dbinstanceidentifier.name}} disk queue depth is elevated ({{value}}). I/O operations may be queuing up.
    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    RDS instance {{dbinstanceidentifier.name}} disk queue depth is critically high ({{value}}). I/O bottleneck detected.
    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# Dashboards
resource "datadog_dashboard" "spellbot_dashboard" {
  title       = "SpellBot Dashboard"
  description = "Metrics and performance dashboard for SpellBot"
  layout_type = "ordered"

  # ==================== INTERACTION PERFORMANCE ====================
  widget {
    group_definition {
      title            = "🎮 Interaction Performance"
      layout_type      = "ordered"
      background_color = "vivid_blue"

      widget {
        timeseries_definition {
          title = "Interaction Latency by Command (avg)"
          request {
            apm_query {
              index        = "*"
              search_query = "env:prod service:spellbot resource_name:spellbot.interactions.*"
              group_by {
                facet = "resource_name"
                limit = 10
                sort_query {
                  aggregation = "avg"
                  facet       = "@duration"
                  order       = "desc"
                }
              }
              compute_query {
                aggregation = "avg"
                facet       = "@duration"
                interval    = 3600000
              }
            }
          }
        }
      }

      widget {
        timeseries_definition {
          title = "Interactions per Hour by Type"
          request {
            apm_query {
              index        = "*"
              search_query = "env:prod service:spellbot resource_name:spellbot.interactions.*"
              group_by {
                facet = "resource_name"
                limit = 10
                sort_query {
                  aggregation = "count"
                  order       = "desc"
                }
              }
              compute_query {
                aggregation = "count"
                interval    = 3600000
              }
            }
          }
        }
      }
    }
  }

  # ==================== DISCORD API PERFORMANCE ====================
  widget {
    group_definition {
      title            = "💬 Discord API Performance"
      layout_type      = "ordered"
      background_color = "vivid_purple"

      widget {
        timeseries_definition {
          title = "Discord API Calls by Status"
          request {
            apm_query {
              index        = "*"
              search_query = "env:prod service:discord"
              group_by {
                facet = "status"
                limit = 10
                sort_query {
                  aggregation = "count"
                  order       = "desc"
                }
              }
              compute_query {
                aggregation = "count"
                interval    = 3600000
              }
            }
          }
        }
      }

      widget {
        timeseries_definition {
          title = "Discord API Latency (avg)"
          request {
            apm_query {
              index        = "*"
              search_query = "env:prod service:discord"
              group_by {
                facet = "resource_name"
                limit = 10
                sort_query {
                  aggregation = "avg"
                  facet       = "@duration"
                  order       = "desc"
                }
              }
              compute_query {
                aggregation = "avg"
                facet       = "@duration"
                interval    = 3600000
              }
            }
          }
        }
      }
    }
  }

  # ==================== DATABASE PERFORMANCE ====================
  widget {
    group_definition {
      title            = "🗄️ Database Performance"
      layout_type      = "ordered"
      background_color = "vivid_green"

      widget {
        timeseries_definition {
          title = "Postgres Query Latency (avg)"
          request {
            formula {
              formula_expression = "query1"
            }
            query {
              event_query {
                name        = "query1"
                data_source = "spans"
                search {
                  query = "env:prod @base_service:spellbot @db.system:postgresql"
                }
                indexes = ["*"]
                group_by {
                  facet = "resource_name"
                  limit = 10
                  sort {
                    aggregation = "avg"
                    metric      = "@duration"
                    order       = "desc"
                  }
                }
                compute {
                  aggregation = "avg"
                  metric      = "@duration"
                  interval    = 3600000
                }
              }
            }
          }
        }
      }

      widget {
        timeseries_definition {
          title = "Postgres Queries per Hour"
          request {
            formula {
              formula_expression = "query1"
            }
            query {
              event_query {
                name        = "query1"
                data_source = "spans"
                search {
                  query = "env:prod @base_service:spellbot @db.system:postgresql"
                }
                indexes = ["*"]
                group_by {
                  facet = "resource_name"
                  limit = 10
                  sort {
                    aggregation = "count"
                    order       = "desc"
                  }
                }
                compute {
                  aggregation = "count"
                  interval    = 3600000
                }
              }
            }
          }
        }
      }

      widget {
        timeseries_definition {
          title = "RDS Database Connections"
          request {
            query {
              metric_query {
                name  = "query1"
                query = "avg:aws.rds.database_connections{dbinstanceidentifier:spellbot*} by {dbinstanceidentifier}"
              }
            }
            formula {
              formula_expression = "query1"
            }
          }
          marker {
            display_type = "warning dashed"
            value        = "y = 80"
            label        = "Warning (80)"
          }
          marker {
            display_type = "error dashed"
            value        = "y = 100"
            label        = "Critical (100)"
          }
        }
      }

      widget {
        timeseries_definition {
          title = "DB Connection Errors"
          request {
            formula {
              formula_expression = "query1"
            }
            query {
              event_query {
                name        = "query1"
                data_source = "spans"
                search {
                  query = "env:prod @db.system:postgresql status:error"
                }
                indexes = ["*"]
                compute {
                  aggregation = "count"
                  interval    = 300000
                }
              }
            }
          }
        }
      }
    }
  }

  # ==================== ERROR TRACKING ====================
  widget {
    group_definition {
      title            = "🚨 Error Tracking"
      layout_type      = "ordered"
      background_color = "vivid_orange"

      widget {
        timeseries_definition {
          title = "Errors by System Service"
          request {
            formula {
              formula_expression = "spellbot"
              alias              = "spellbot"
            }
            formula {
              formula_expression = "spellapi"
              alias              = "spellapi"
            }
            formula {
              formula_expression = "postgres"
              alias              = "postgres"
            }
            formula {
              formula_expression = "redis"
              alias              = "redis"
            }
            formula {
              formula_expression = "discord"
              alias              = "discord"
            }
            query {
              event_query {
                name        = "spellbot"
                data_source = "spans"
                search {
                  query = "env:prod service:spellbot status:error -@db.system:postgresql -@base:*discord*"
                }
                indexes = ["*"]
                compute {
                  aggregation = "count"
                  interval    = 3600000
                }
              }
            }
            query {
              event_query {
                name        = "spellapi"
                data_source = "spans"
                search {
                  query = "env:prod service:spellapi status:error"
                }
                indexes = ["*"]
                compute {
                  aggregation = "count"
                  interval    = 3600000
                }
              }
            }
            query {
              event_query {
                name        = "postgres"
                data_source = "spans"
                search {
                  query = "env:prod @db.system:postgresql status:error"
                }
                indexes = ["*"]
                compute {
                  aggregation = "count"
                  interval    = 3600000
                }
              }
            }
            query {
              event_query {
                name        = "redis"
                data_source = "spans"
                search {
                  query = "env:prod operation_name:redis.command status:error"
                }
                indexes = ["*"]
                compute {
                  aggregation = "count"
                  interval    = 3600000
                }
              }
            }
            query {
              event_query {
                name        = "discord"
                data_source = "spans"
                search {
                  query = "env:prod @base:*discord* status:error"
                }
                indexes = ["*"]
                compute {
                  aggregation = "count"
                  interval    = 3600000
                }
              }
            }
          }
        }
      }

      widget {
        timeseries_definition {
          title = "Warnings (Expected Errors)"
          request {
            formula {
              formula_expression = "query1"
            }
            query {
              event_query {
                name        = "query1"
                data_source = "spans"
                search {
                  query = "env:prod service:spellbot"
                }
                indexes = ["*"]
                group_by {
                  facet = "@warning.type"
                  limit = 10
                  sort {
                    aggregation = "count"
                    order       = "desc"
                  }
                }
                compute {
                  aggregation = "count"
                  interval    = 3600000
                }
              }
            }
          }
        }
      }
    }
  }

  # ==================== GAME LINK SERVICES ====================
  widget {
    group_definition {
      title            = "🎲 Game Link Services"
      layout_type      = "ordered"
      background_color = "vivid_yellow"

      widget {
        timeseries_definition {
          title = "Game Link Creation by Platform"
          request {
            apm_query {
              index        = "*"
              search_query = "env:prod service:spellbot operation_name:spellbot.client.create_game_link"
              group_by {
                facet = "@link_service"
                limit = 10
                sort_query {
                  aggregation = "count"
                  order       = "desc"
                }
              }
              compute_query {
                aggregation = "count"
                interval    = 3600000
              }
            }
          }
        }
      }

      widget {
        timeseries_definition {
          title = "Game Link Creation Latency by Service (avg)"
          request {
            apm_query {
              index        = "*"
              search_query = "env:prod service:spellbot operation_name:spellbot.client.create_game_link"
              group_by {
                facet = "@link_service"
              }
              compute_query {
                aggregation = "avg"
                facet       = "@duration"
                interval    = 1800000
              }
            }
          }
        }
      }
    }
  }

  # ==================== WEB API ====================
  widget {
    group_definition {
      title            = "🌐 Web API"
      layout_type      = "ordered"
      background_color = "vivid_pink"

      widget {
        timeseries_definition {
          title = "Web API Requests by Endpoint"
          request {
            formula {
              formula_expression = "query1"
            }
            query {
              event_query {
                name        = "query1"
                data_source = "spans"
                search {
                  query = "env:prod service:spellapi"
                }
                indexes = ["*"]
                group_by {
                  facet = "resource_name"
                  limit = 10
                  sort {
                    aggregation = "count"
                    order       = "desc"
                  }
                }
                compute {
                  aggregation = "count"
                  interval    = 3600000
                }
              }
            }
          }
        }
      }
    }
  }

  # ==================== LOGS & TRACES ====================
  widget {
    group_definition {
      title            = "📋 Logs & Traces"
      layout_type      = "ordered"
      background_color = "gray"

      # Recent Error Spans
      widget {
        query_table_definition {
          title = "Recent Error Spans"
          request {
            formula {
              formula_expression = "query1"
              limit {
                count = 25
                order = "desc"
              }
            }
            query {
              event_query {
                name        = "query1"
                data_source = "spans"
                search {
                  query = "env:prod status:error"
                }
                indexes = ["*"]
                group_by {
                  facet = "resource_name"
                  limit = 25
                  sort {
                    aggregation = "count"
                    order       = "desc"
                  }
                }
                compute {
                  aggregation = "count"
                }
              }
            }
          }
        }
      }

      # Recent Warning Spans
      widget {
        query_table_definition {
          title = "Recent Warning Spans"
          request {
            formula {
              formula_expression = "query1"
              limit {
                count = 25
                order = "desc"
              }
            }
            query {
              event_query {
                name        = "query1"
                data_source = "spans"
                search {
                  query = "env:prod @warning.type:*"
                }
                indexes = ["*"]
                group_by {
                  facet = "@warning.type"
                  limit = 25
                  sort {
                    aggregation = "count"
                    order       = "desc"
                  }
                }
                compute {
                  aggregation = "count"
                }
              }
            }
          }
        }
      }

      # Live Log Stream - Errors
      widget {
        log_stream_definition {
          title               = "Error Logs (Live)"
          indexes             = ["*"]
          query               = "environment:prod status:error"
          columns             = ["host", "service", "status"]
          show_date_column    = true
          show_message_column = true
          message_display     = "expanded-md"
          sort {
            column = "time"
            order  = "desc"
          }
        }
      }

      # Live Log Stream - Warnings
      widget {
        log_stream_definition {
          title               = "Warning Logs (Live)"
          indexes             = ["*"]
          query               = "environment:prod status:warn"
          columns             = ["host", "service", "status"]
          show_date_column    = true
          show_message_column = true
          message_display     = "expanded-md"
          sort {
            column = "time"
            order  = "desc"
          }
        }
      }
    }
  }
}

# Queries
resource "datadog_monitor" "Abnormal_change_in_p75_latency_for_postgres" {
  name                = "Postgres p75 latency anomaly (signal)"
  type                = "query alert"
  query               = <<EOT
avg(last_1w):anomalies(p75:trace.postgres.query{env:prod,service:postgres,span.kind:client}, 'agile', 4, direction='both', interval=120, alert_window='last_1h', count_default_zero='true', seasonality='daily') >= 1
EOT
  message             = <<-EOT
    {{#is_alert}}
    Signal: Postgres p75 latency has deviated significantly from its baseline. Notifications are dispatched via the composite monitor `Abnormal change in p75 latency for postgres`.
    {{/is_alert}}
  EOT
  tags                = ["service:postgres", "env:prod"]
  include_tags        = false
  on_missing_data     = "show_no_data"
  require_full_window = false
  monitor_thresholds {
    critical = 1
  }
  monitor_threshold_windows {
    recovery_window = "last_30m"
    trigger_window  = "last_1h"
  }
}

resource "datadog_monitor" "postgres_p75_latency_absolute_floor" {
  name                = "Postgres p75 latency above 50ms (signal)"
  type                = "query alert"
  query               = <<-EOT
    avg(last_30m):p75:trace.postgres.query{env:prod,service:postgres,span.kind:client} > 0.05
  EOT
  message             = <<-EOT
    {{#is_alert}}
    Signal: Postgres p75 latency has exceeded 50ms sustained over the last 30 minutes. Notifications are dispatched via the composite monitor `Abnormal change in p75 latency for postgres`.
    {{/is_alert}}
  EOT
  tags                = ["service:postgres", "env:prod"]
  include_tags        = false
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 0.05
  }
}

resource "datadog_monitor" "postgres_p75_latency_abnormal" {
  name    = "Abnormal change in p75 latency for postgres"
  type    = "composite"
  query   = "${datadog_monitor.Abnormal_change_in_p75_latency_for_postgres.id} && ${datadog_monitor.postgres_p75_latency_absolute_floor.id}"
  message = <<-EOT
    {{#is_alert}}
    service:postgres has an abnormal change in latency. The 75th percentile latency has deviated significantly from baseline AND exceeded 50ms sustained.

    @${var.alert_email}
    {{/is_alert}}
  EOT
  tags    = ["service:postgres", "env:prod"]
}

# SQLAlchemy Connection Pool Alerts
resource "datadog_monitor" "sqlalchemy_pool_timeout" {
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 1
  }
  name    = "SpellBot: SQLAlchemy Connection Pool Timeouts"
  type    = "log alert"
  tags    = ["service:spellbot", "env:prod"]
  query   = <<-EOT
    logs("environment:prod (\"pool timeout\" OR \"QueuePool limit\" OR \"connection pool exhausted\")").index("*").rollup("count").last("5m") > 1
  EOT
  message = <<-EOT
    {{#is_alert}}
    SpellBot is experiencing database connection pool timeouts. This indicates the pool is exhausted.

    Possible causes:
    - Too many concurrent database operations
    - Long-running queries holding connections
    - Pool size too small for current load

    Check current pool settings (per process; prod runs 1 bot + 4 gunicorn workers):
    - DATABASE_POOL_SIZE: 5
    - DATABASE_POOL_MAX_OVERFLOW: 10

    @${var.alert_email}
    {{/is_alert}}
  EOT
}

# Log Pipelines
resource "datadog_logs_custom_pipeline" "spellbot_ecs" {
  name       = "SpellBot ECS"
  is_enabled = true
  filter {
    query = "source:ecs @aws.awslogs.logGroup:/ecs/spellbot-*"
  }
  processor {
    category_processor {
      name       = "Tag ECS container as component:bot|api|agent"
      is_enabled = true
      target     = "component"
      category {
        name = "bot"
        filter {
          query = "@aws.awslogs.logStream:spellbot/*"
        }
      }
      category {
        name = "api"
        filter {
          query = "@aws.awslogs.logStream:gunicorn/*"
        }
      }
      category {
        name = "agent"
        filter {
          query = "@aws.awslogs.logStream:datadog/*"
        }
      }
    }
  }
  processor {
    attribute_remapper {
      name                 = "Promote component attribute to tag"
      is_enabled           = true
      sources              = ["component"]
      source_type          = "attribute"
      target               = "component"
      target_type          = "tag"
      preserve_source      = false
      override_on_conflict = false
    }
  }
}

resource "datadog_monitor" "postgres_connection_errors" {
  on_missing_data     = "default"
  require_full_window = false
  monitor_thresholds {
    critical = 5
    warning  = 2
  }
  name    = "SpellBot: PostgreSQL Connection Errors"
  type    = "trace-analytics alert"
  tags    = ["service:spellbot", "env:prod"]
  query   = <<-EOT
    trace-analytics("env:prod @db.system:postgresql status:error").rollup("count").last("5m") > 5
  EOT
  message = <<-EOT
    {{#is_warning}}
    SpellBot is experiencing occasional PostgreSQL connection errors.
    Count: {{value}} errors in the last 5 minutes.

    @${var.alert_email}
    {{/is_warning}}
    {{#is_alert}}
    SpellBot is experiencing a HIGH number of PostgreSQL connection errors.
    Count: {{value}} errors in the last 5 minutes.

    This may indicate:
    - Database connectivity issues
    - Connection pool exhaustion
    - Network problems between app and database

    @${var.alert_email}
    {{/is_alert}}
  EOT
}
