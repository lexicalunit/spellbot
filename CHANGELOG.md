# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/en/1.0.0/)
and this project adheres to [Semantic Versioning](http://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [v25.1.4](https://github.com/lexicalunit/spellbot/releases/tag/v25.1.4) - 2027-01-01

### Changed

- Raises the block list limit from 50 to 200 users.

## [v25.1.3](https://github.com/lexicalunit/spellbot/releases/tag/v25.1.3) - 2026-12-31

### Fixed

- The CSV export button shows that the export is being prepared until the download starts.

## [v25.1.2](https://github.com/lexicalunit/spellbot/releases/tag/v25.1.2) - 2026-12-30

### Changed

- CSV export links opened from outside the site now go to the record page, to deter scrapers.

### Fixed

- Exporting a very large channel or user history as CSV no longer freezes the web server.
- Channel CSV exports are limited across all web workers, so retries can't tie up every one.

## [v25.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v25.1.1) - 2026-12-22

### Fixed

- Admin dashboard panels run a few at a time, so reloads can't overload the database.
- Admin dashboard panels are reused for five minutes, and repeat requests share one fetch.
- Admin dashboard queries that run past the load balancer's timeout are now cancelled.
- Changing an admin dashboard filter cancels the requests it replaces.
- New player counts read only the plays in the chosen period instead of every play ever recorded.
- Daily, weekly, and monthly active players are counted in one query instead of up to four.
- The admin dashboard's player growth chart reuses the user activity data instead of fetching it.

## [v25.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v25.1.0) - 2026-12-17

### Added

- Support for EDHPlay!
- Translated the EDHPlay pending message in every language.
- Listed EDHPlay alongside the other game services in the README, features, and docs site.

## [v25.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v25.0.1) - 2026-12-15

### Changed

- Updated dependencies.

## [v25.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v25.0.0) - 2026-12-14

### Changed

- Brackets are renamed Exhibition, Battlecruiser, Clash, High-power, and Unlimited.
- cEDH is no longer a bracket: cEDH games have no bracket and bracket 5 means Unlimited.
- Channels defaulting to bracket 5 now default to the cEDH format instead.
- Alerts for bracket 5 now alert on cEDH games instead.
- Convoke cEDH games are sent as cEDH instead of bracket 5.

## [v24.1.8](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.8) - 2026-12-06

### Fixed

- A channel's extra message now notifies people it pings, by being sent after the game post.
- A channel's extra message can ping a role as `<@&role name>` and a user as `<@user ID>`.
- Games that are already full when they're posted don't ping anyone.

## [v24.1.7](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.7) - 2026-12-01

### Changed

- The Castlog and Convoke monitors now ignore a lone failed request and alert on three or more.

### Fixed

- The game page no longer shows who is queued in a pending blind game, only how many.
- `/rematch` now refuses when anyone from the last game has blocked another player in it.
- `/rematch` can be used at most twice an hour per user.
- `/lfg` friends and `/game` players must be members of the server.
- The owner SQL console now runs as a SELECT-only role set in `SQL_CONSOLE_DATABASE_URL`.
- The SQL console refuses a role that can do more than SELECT, and only accepts a JSON body.
- Game posts escape markdown in rules, player names and war titles, so they can't hide links.
- Awards can't give or take roles with moderator permissions or SpellBot admin or mod roles.
- The website reads a request's body, with a 10 second limit, before using the database.
- Analytics membership checks stop asking Discord about servers SpellBot can't see.
- Analytics membership checks honor Discord's rate limits.
- Game reports can't set times in the future, which could break the public queues pages.
- Queue notifications are only for members of publicly listed servers.
- Each person gets at most 5 queue notification DMs per window, so nobody can use up the budget.

### Removed

- The `/move_user` command.

## [v24.1.6](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.6) - 2026-11-18

### Changed

- Adds the PIN to the Convoke URL in DMs even when Mythic Track is disabled.

## [v24.1.5](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.5) - 2026-11-17

### Changed

- Adds the MT PIN to the Convoke URL in DMs.

## [v24.1.4](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.4) - 2026-11-11

### Fixed

- PIN verification now refuses a game's requests once it has had too many wrong PINs, even a right one, and requires the PIN to be a string of 6 digits.
- The API turns away clients that sent too many bad tokens before looking the token up.
- Unexpected errors from PIN verification no longer echo the error's text back to the caller.

## [v24.1.3](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.3) - 2026-11-10

### Fixed

- Server moderators can no longer change, forget, or view the settings of another server's channels.
- Website moderator checks now skip unknown servers, back off when Discord rate limits us, and are rate limited per user, so they can't spend the bot's Discord request budget.
- CSV exports no longer include game join links that the viewer isn't allowed to see.
- The record API now only DMs a game's own players, and shows commanders as escaped plain text.
- CSV exports quote names that would otherwise run as formulas when opened in a spreadsheet.
- Block lists are capped at 50 users, and the website only blocks users SpellBot already knows.
- Record pages and CSV exports are rate limited per visitor, and exports run a few at a time and no longer hold a database connection while downloading.
- `/war` autocomplete reuses Convoke's list of live Guild Wars for a minute instead of asking Convoke on every keystroke.
- Malformed ids, page numbers, dates, signatures, and timezone cookies on the website and API now get a 4xx response or are ignored, instead of a server error.

### Added

- API tokens can be limited to a single endpoint with scopes like `game:verify` or `game:record`.
- Website pages send a Content-Security-Policy that only runs SpellBot's own and pinned scripts.

## [v24.1.2](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.2) - 2026-11-10

### Added

- The media kit now has a logo and a wordmark with a white outline, for dark backgrounds.

### Fixed

- Recording a game via the API no longer fails when the tracker isn't one of the game's players.

### Changed

- Updated dependencies.

## [v24.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.1) - 2026-11-04

### Changed

- The web server's error logs are now JSON, so tracebacks reach Datadog as one error log.
- Malformed HTTP requests from clients now log as warnings rather than errors.
- The application error monitor now alerts on any error log or plain-text traceback.
- Each outside service now has its own monitor that alerts when it fails and when it recovers.
- Outside service failures re-alert every two hours while they last, not on every error.

### Fixed

- Fixed a `zlib.error` traceback when a client disconnects as a CSV export finishes.

## [v24.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v24.1.0) - 2026-11-04

### Added

- Added `make secret-token` to generate a `SECRET_TOKEN`.
- Added translation checks for broken links, mismatched placeholders, and unbalanced bold.
- Added an owner-only API Tokens panel to the admin dashboard to create and revoke tokens.
- Added `TRUSTED_PROXY_HOPS` so rate limits use the real client IP behind a load balancer.
- Added `make translations` to sync every language's `.po` file with `messages.pot`.
- Web request spans in Datadog now carry the client's IP as `client_ip`.

### Changed

- The bot now requires `SECRET_TOKEN` to start.
- The web server now requires both `SECRET_TOKEN` and `SESSION_SECRET_KEY` to start.
- `API_BASE_URL` now defaults to `http://localhost:3008`.
- Web security headers now apply to error pages, such as 404s, too.
- Removed the deprecated `X-XSS-Protection` header.
- The web server now sends `Strict-Transport-Security` when served over HTTPS.
- Chart scripts now load pinned to exact versions with integrity hashes.
- The `Server` header no longer reveals Python and aiohttp versions.
- Replaced `python-dateutil` with the standard library.
- The dev shell (`shell.py`) no longer needs `nest-asyncio`.
- Removed unused dev dependencies.
- Test coverage no longer accumulates across local runs.
- API tokens are now stored as SHA-256 hashes; existing tokens keep working.
- Admin status is now re-checked every 5 minutes, so `!demote` takes effect quickly.
- Sign-in pages now explain which settings are missing instead of a bare 503.
- Removed the direct `wrapt` dependency.
- Moved translations from YAML to gettext `.po` files and replaced `python-i18n` with Babel.
- Plurals now follow each language's own rules, including Polish's three forms.
- Building game data now takes six queries for any number of games, instead of about eight each.
- Awarding roles now takes three queries for any number of players, instead of three each.
- Refreshing a player's other game posts now loads those games in one batch.
- Models no longer import data classes or open database sessions; that lives in the services.
- Removed the unused `channels` and `awards` lists from guild data.
- Split `lfg_action.py` into `game_start.py`, `game_posts.py` and `guild_war.py` helpers.
- Replaced the repeated span-tagging blocks with a `tag_span()` helper.
- Replaced module `global` statements with small holder objects.
- Tested code that was excluded from coverage, removing 42 `pragma: no cover` lines.
- Tests now fake collaborators with decoy, monkeypatch, and helpers in `tests/mocks`.
- Tests fake Redis and outside HTTP APIs with in-memory stand-ins instead of mocks.
- Ruff now bans `unittest.mock` and `pytest_mock`; removed the `pytest-mock` dependency.
- Tests reach faked operations as `operations.safe_x`, so their stubs are type checked.
- Added a check, with a fixer in `scripts/packed_brackets.py`, for lists packed onto one line.

### Fixed

- Fixed broken links in the Danish, Greek, Italian, and Japanese translations.
- Fixed the French Mythic Track message, which said the feature was on after turning it off.
- Fixed wording in the French, German, Japanese, and Tagalog translations.
- Fixed rate limiting behind the ALB, which put every client in one shared bucket.
- Fixed Discord HTTP spans in Datadog closing before the request ran.
- Fixed the first new API tokens colliding with the ids of tokens that were added by hand.
- Fixed French plurals for zero, which now read "0 partie" instead of "0 parties".
- Fixed "autres joueur" in the French message for waiting on one more player.
- Fixed `/move_user` failing with a database error for any user who had played a game.
- Fixed deleting a voice channel reporting failure even when the channel was deleted.

## [v24.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v24.0.2) - 2026-11-03

### Changed

- Improved website footer.
- Update the CTA for SpellBot settings and notifications.

### Added

- Hupper reload for i18n file changes.

## [v24.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v24.0.1) - 2026-11-03

### Added

- Added Guild War (`/war`) usage over time, by server, and by war to the admin dashboard.

### Fixed

- Guild War posts no longer expire or vanish while their Convoke table may be in use.
- When SpellBot stops taking players for a Guild War game, its post links to the Convoke table.
- A game reported as played on Convoke is now started, crediting its players known to SpellBot.

## [v24.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v24.0.0) - 2026-11-03

### Added

- Added TO mode, competitive mode, Playgroup Live, and Castlog graphs to the admin dashboard.
- Games now record if their channel had TO mode or competitive mode on when they were created.
- Added a most active server per service table to the admin dashboard.
- Added a share column to the most active server per language table.

### Changed

- Replaced pyright with ty for static type checking.
- Dashboard cohort retention uses monthly cohorts for wide date ranges and shows up to 12 periods.
- Guild analytics now use the admin dashboard's queries and definitions.
- Dashboard charts count games by start time, and expired games by creation time.
- Refactored the bot, services, and web code to share helpers instead of duplicating logic.

### Removed

- Removed the `/verify` and `/unverify` commands.
- Removed the auto-verify, verified only, and unverified only channel settings.
- Removed the verified only and unverified only award settings.
- User verification data is kept in the database.

### Fixed

- The `${game_bracket}` MOTD placeholder no longer reads "Bracket Bracket 1: ...".
- `/leave_all` now updates every post of a game shared in more than one channel.
- Posts of games that lose players are now refreshed in their own channels.
- `/start` and `/game` now refresh the posts of games their players were queued in.
- The `/game` bracket option now has a description.
- Game notification DMs no longer show "Bracket: None" for games without a bracket.
- Banned users can no longer link a Playgroup Live account.
- The notice on posts of games that expire in the background is now translated.
- Unhandled command errors are logged with the name of the command.
- The game record API now returns 400 instead of 500 for malformed requests.
- The admin dashboard no longer shows stale data after quickly switching filters.
- EDHLab link requests no longer retry errors that can't succeed.
- Removed an always-true assertion from the game view's join handler.

## [v23.1.2](https://github.com/lexicalunit/spellbot/releases/tag/v23.1.2) - 2026-11-03

### Changed

- Updated dependencies.

## [v23.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v23.1.1) - 2026-10-28

### Changed

- Raise timeouts for Castlog.gg integration.

## [v23.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v23.1.0) - 2026-10-28

### Added

- Convoke games now show a link to the Convoke guild linked to the Discord server, so players can discover and join it. Server moderators can turn this off from the server settings page.

## [v23.0.3](https://github.com/lexicalunit/spellbot/releases/tag/v23.0.3) - 2026-10-26

## Changed

- Updated dependencies.

## [v23.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v23.0.2) - 2026-10-22

### Fixed

- SpellBot no longer requires the Manage Messages permission to delete its own game posts.

## [v23.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v23.0.1) - 2026-10-22

### Fixed

- When the last player leaves a game and SpellBot can't delete the game post, the post is now updated to say the game was deleted and to check the Manage Messages permission, instead of still showing the player in the game.

## [v23.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v23.0.0) - 2026-10-14

### Removed

- Removed Table Stream support, the service has shut down. Channels defaulting to Table Stream are moved to Convoke by a migration.

## [v22.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v22.2.0) - 2026-10-07

### Changed

- Block bots and crawlwers.

## [v22.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v22.1.0) - 2026-10-06

### Changed

- Updated dependencies, including SQLAlchemy 2.1.
- Converted all database models to typed `Mapped[...]` / `mapped_column(...)` declarations. The database schema is unchanged.

### Removed

- Removed the `postgresql-audit` and `sqlalchemy-utils` dependencies. The settings audit trigger SQL now lives in `src/spellbot/audit_sql/`; the audit schema and triggers are unchanged.

## [v22.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v22.0.1) - 2026-10-06

### Fixed

- Fixes a bug where a channel gets forgotten in one process but not the other.

## [v22.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v22.0.0) - 2026-10-05

### Changed

- Note upgrade to Postgres 17.9.
- SpellBot no longer requests the privileged Server Members or Message Content intents.
- Award roles are now assigned by fetching the member from Discord when they aren't cached.

### Removed

- Removed the `/watch`, `/unwatch`, and `/watched` commands, moderator DM notifications about watched players, and the watch status in `/user_info`. Existing watch notes are deleted by a migration.

## [v21.12.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.12.0) - 2026-09-24

### Changed

- Server logos on spellbot.io and in COMMUNITY.md now follow each server's own Discord icon, served through a new `/g/{guild}/icon` redirect, instead of images checked into the repo.

## [v21.11.1](https://github.com/lexicalunit/spellbot/releases/tag/v21.11.1) - 2026-09-24

### Changed

- Updated dependencies.
- Group vitest and peer dependencies in dependabot config.

### Fixed

- Ensure ddtrace is disabled for test suite.
- Fixes a number of unit test warnings.

## [v21.11.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.11.0) - 2026-09-19

### Fixed

- `/start` now needs at least one other player, instead of shrinking the game to a single seat that the link services reject.
- Integrations no longer retry a 4xx response, which can only fail again, and now log the response body so a rejected request says which field was wrong.
- Discord rate limits (429) are recorded as warnings, like Discord's 503s already were, rather than paging as bot errors, and are now alerted on by volume instead.
- The guild analytics page no longer asks Discord whether each of its top players is still a member on every load. A confirmed membership is trusted for a week, and the page stops asking at all once Discord starts refusing.
- Concurrent requests for the same viewer now share one moderator lookup instead of each calling Discord, and a failed lookup is no longer cached, so a transient Discord error can't lock a moderator out for the length of the cache TTL.
- A guild's role definitions are now cached for an hour and shared between everyone viewing that guild, roughly halving the Discord calls a moderator check costs. Being granted an existing role still takes effect as quickly as before, and a newly created or renamed role is picked up right away rather than waiting out the hour.
- Added monitors for sustained Discord rate limiting (both from the bot and from the web app's direct REST calls) and for storms of Discord gateway/API transport errors, so the noise excluded from the error monitor is still caught when it becomes systemic.

### Changed

- Reported errors now carry the real exception type and message on the trace instead of a hardcoded `OperationalError`, and are counted once per failure for alerting.

## [v21.10.1](https://github.com/lexicalunit/spellbot/releases/tag/v21.10.1) - 2026-09-13

### Changed

- For guild wars, create the Convoke game before being fully seated.

## [v21.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.10.0) - 2026-09-10

### Added

- Support for a status widget.

## [v21.9.2](https://github.com/lexicalunit/spellbot/releases/tag/v21.9.2) - 2026-09-10

### Changed

- Updated configuration for database connection pool.
- Better thresholds for RDS monitors.

## [v21.9.1](https://github.com/lexicalunit/spellbot/releases/tag/v21.9.1) - 2026-08-30

### Changed

- Post-game reports forwarded to castlog.gg now carry the SpellBot game id so castlog can tell a
  re-report of a match it already has from a brand new match.
- A post-game report that loses the stale-write guard is no longer forwarded to castlog.gg.
- Post-game report `links` now accumulate across reports instead of being replaced, so a report
  that only knows about one tracker no longer drops the others from the game detail page.

## [v21.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.9.0) - 2026-08-29

### Added

- Adds an integration with castlog.gg!

## [v21.8.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.8.0) - 2026-08-08

### Added

- Adds a per-channel "Competitive mode" setting that creates Convoke games in competitive mode.

## [v21.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.7.0) - 2026-08-05

### Added

- Adds support for Convoke Guild Wars!

## [v21.6.2](https://github.com/lexicalunit/spellbot/releases/tag/v21.6.2) - 2026-08-01

### Fixed

- Don't trigger PD alert for "unknown channel" errors.

## [v21.6.1](https://github.com/lexicalunit/spellbot/releases/tag/v21.6.1) - 2026-07-27

### Fixed

- Fix FK issue when a user logs into SpellBot without ever having used the bot before.

## [v21.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.6.0) - 2026-07-19

### Added

- Disability pride month logo.

## [v21.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.5.0) - 2026-07-15

### Added

- Added tests for i18n configuration files.

### Changed

- More unified style across the website.

### Fixed

- Fixed logout for admin users.

## [v21.4.1](https://github.com/lexicalunit/spellbot/releases/tag/v21.4.1) - 2026-07-14

### Changed

- Changed the Convoke API timeout to 3 seconds.

## [v21.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.4.0) - 2026-07-12

### Added

- Post-game reporting: a `POST /api/game/{game}/metadata` endpoint lets the game service (e.g. Convoke) report match results — match time, winner, each player's commander, and links to external trackers — which are stored on the game and shown on its public detail page.
- More formatting tools.
- npm Dependabot coverage; vendor the docs site's frontend libraries (jQuery, Bootstrap, popper, Font Awesome) from npm instead of pinned CDN URLs.
- Trim unused beautiful-jekyll theme features from the docs site: blog posts (post/home layouts, tags, RSS feed, pagination), all comment providers and Staticman, navbar search, MathJax, the minimal layout, and disabled analytics providers (kept gtag). Removed the third-party CDN scripts these pulled in along the way.
- Use oxfmt to format css files.
- License checker on npm dependencies.
- Handle cooldown errors and message-not-found errors.

## [v21.3.2](https://github.com/lexicalunit/spellbot/releases/tag/v21.3.2) - 2026-06-19

### Changed

- Updated translations.

## [v21.3.1](https://github.com/lexicalunit/spellbot/releases/tag/v21.3.1) - 2026-06-19

### Changed

- Don't show the game link on the channel record page or for other players.

## [v21.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.3.0) - 2026-06-18

### Added

- Adds a "share this page" link for the analytics page.

### Changed

- Mods/admins can now simply log in to view a server's analytics page.

### Removed

- Removed the `/analytics` command since the analytics page is now available to mods/admins without it.

## [v21.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v21.2.1) - 2026-06-16

### Changed

- Updated dependencies.

### Fixed

- Remove some noisy logging in data export code.

## [v21.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.2.0) - 2026-06-14

### Added

- Added i18n for web pages.

### Fixed

- Fix links vs buttons in records pages.

## [v21.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.1.0) - 2026-06-14

### Changed

- Dedicated awards management page.
- Unified login.
- CSS tweaks for readability.

## [v21.0.5](https://github.com/lexicalunit/spellbot/releases/tag/v21.0.5) - 2026-06-13

### Fixed

- Fixes a possible race condition in /lfg and Join button handling.

## [v21.0.4](https://github.com/lexicalunit/spellbot/releases/tag/v21.0.4) - 2026-06-13

### Changed

- Don't allow anonymous users to view the game link for games played on servers that have private links enabled.

## [v21.0.3](https://github.com/lexicalunit/spellbot/releases/tag/v21.0.3) - 2026-06-13

### Changed

- Clean up styles and templates.

## [v21.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v21.0.2) - 2026-06-13

### Changed

- Unified style across various records and active queues pages.

## [v21.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v21.0.1) - 2026-06-12

### Added

- More links in the headers of the website for easier navigation.

## [v21.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v21.0.0) - 2026-06-12

### Changed

- Removed a number of commands in favor of using the website to manage settings and view records.

## [v20.13.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.13.1) - 2026-06-11

### Fixed

- Fix server/channel settings viewer permissions when viewer is owner.

## [v20.13.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.13.0) - 2026-06-11

### Added

- Links from channel and game records to guild records.
- Allow moderators/admins to modify channel and guild data via the website.
- Adds a Tournament Organizer mode for channels.
- Audit trail for guild and channel settings changes.

## [v20.12.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.12.1) - 2026-06-11

### Changed

- Improved login behavior.

## [v20.12.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.12.0) - 2026-06-10

### Added

- Adds a simple SQL query endpoint for debugging and analytics.
- Fixed CSS for visited links.
- Added controls for toggling promotion on guilds.

## [v20.11.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.11.0) - 2026-06-09

### Added

- Added a server page with details that links to the notifications page and channel histories.

## [v20.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.10.0) - 2026-06-09

### Added

- Added a `make dev` command for easier local development.
- A CTA for notification support so people can discover this feature more easily.

## [v20.9.2](https://github.com/lexicalunit/spellbot/releases/tag/v20.9.2) - 2026-06-03

### Changed

- Allow alert notifications to restore to previous values upon undelete.
- Updated dependencies.

## [v20.9.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.9.1) - 2026-05-31

### Changed

- Don't rate limit DMs for game starts.

## [v20.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.9.0) - 2026-05-31

### Added

- Active hours filter for guild notifications. Users can pick a daily start/end
  hour (up to 8 hours) in their local browser timezone, and notification DMs
  will only be sent during that window.

## [v20.8.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.8.1) - 2026-05-30

### Fixed

- Notification DMs are no longer starved by game-start DM traffic. The DM rate
  limiter now uses a separate sliding window per DM kind, so a busy server's
  game-start DMs can't fill the shared bucket and lock out alert notifications.

## [v20.8.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.8.0) - 2026-05-30

### Added

- Allow users to turn off notifications for a server.
- Show if a server has notifications turned on or off in the queues page.

## [v20.7.5](https://github.com/lexicalunit/spellbot/releases/tag/v20.7.5) - 2026-05-30

### Changed

- Even more adjustment to the queues page styles.

## [v20.7.4](https://github.com/lexicalunit/spellbot/releases/tag/v20.7.4) - 2026-05-30

### Changed

- Adjust queues size a bit so server names fit better.

## [v20.7.3](https://github.com/lexicalunit/spellbot/releases/tag/v20.7.3) - 2026-05-30

### Fixed

- Fix security issues with redirect.

## [v20.7.2](https://github.com/lexicalunit/spellbot/releases/tag/v20.7.2) - 2026-05-30

### Fixed

- Fix the color of the notifications bell icon when visited.

## [v20.7.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.7.1) - 2026-05-30

### Changed

- Changed vanity domains to redirects.
- Added "Setup notification" button to cards in the queues page.

## [v20.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.7.0) - 2026-05-30

### Fixed

- Fixes a OAuth login bug for the queues page when using queues.spellbot.io.

### Added

- Adds the Champ de Bataille server.
- New game notifications for players.

## [v20.6.2](https://github.com/lexicalunit/spellbot/releases/tag/v20.6.2) - 2026-05-27

### Changed

- Less tight padding on record pages on mobile.

## [v20.6.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.6.1) - 2026-05-27

### Changed

- Improve SQL query performance for channel records.

## [v20.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.6.0) - 2026-05-27

### Added

- Vanity domains for status and queues.
- Updated tf file for RDS to 17.7.
- Added links to status and queues pages from the main page and README.md.
- Use jekyll redirect plugin for the old /status URL.
- Sorting and filter to records pages.

## [v20.5.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.5.1) - 2026-05-27

### Changed

- Count all displayed games in the active queues list.
- Updates translations.

## [v20.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.5.0) - 2026-05-26

### Changed

- Added a copy guild ID button to the active queues list.
- Show recently filled games in the queues list.

## [v20.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.4.0) - 2026-05-26

### Added

- Added a `/queues.json` endpoint.

## [v20.3.2](https://github.com/lexicalunit/spellbot/releases/tag/v20.3.2) - 2026-05-26

### Added

- Filtering by language on queues list.
- Service information on queues list.

## [v20.3.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.3.1) - 2026-05-26

### Added

- Active queues filtering.

## [v20.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.3.0) - 2026-05-26

### Added

- Adds an active queues page.

### Changed

- Updated translations.

## [v20.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.2.0) - 2026-05-26

### Added

- Translations for Finnish, Italian, and Tagalog.

### Changed

- Change the sort order for queue activity in dashboard.

## [v20.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.1.0) - 2026-05-25

### Added

- Adds more queue depth details to the dashboard.

### Changed

- Reduce twitchiness of the database latency monitor.

## [v20.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v20.0.1) - 2026-05-25

### Added

- Adds some unit testing of JS code.

### Changed

- Adjust styles on user records so word wrapping looks better.

## [v20.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v20.0.0) - 2026-05-25

### Changed

- Renamed `/score` to `/record` since we don't track points or elo anymore.
- Made `/record` return details on all games for a user, rather than just the ones for the server where they ran the command.
- Restyled the record pages to be more consistent with the rest of the site.

## [v19.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v19.4.0) - 2026-05-25

### Added

- Adds seats, bracket, and locale to the user/channel record pages.
- Allow full export of user/channel records as CSVs.
- Adds a Game Details page for each game on the records pages.

## [v19.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v19.3.0) - 2026-05-25

### Fixed

- Fixed the link name in the channel record page.
- Fixed a typo in the `/channels` command.
- Make the awards failure message translatable.
- Apply fixes to translations.
- Adds French translations.
- Adds Spanish translations.
- Adds Greek translations.
- Adds German translations.
- Adds some Tagalog translations.

## [v19.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v19.2.0) - 2026-05-24

### Added

- Adds cohort retention.
- Adds activity heatmap.
- Adds wait time distribution.
- Adds voice adoption.
- Adds blind adoption.
- Adds mythic verification.
- Adds queue depth.
- Upgrade the shm_size on docker-compose.
- Adds a new index to speed up some dashboard queries.

## [v19.1.14](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.14) - 2026-05-24

### Added

- Added Danish translations.

## [v19.1.13](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.13) - 2026-05-24

- Added a bracket leaders table.

### Changed

- Better handling of cEDH vs Casual in dashboard.

## [v19.1.12](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.12) - 2026-05-24

### Changed

- Updated README and main webpage to reflect the current state of Discord user settings.
- Updated the screenshots used in the README and on the website.
- Complete Swedish translation.
- Some Greek translations.

## [v19.1.11](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.11) - 2026-05-24

### Added

- Japanese translation.
- More Polish translations.
- Adds some Swedish translations.

## [v19.1.10](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.10) - 2026-05-23

### Added

- Polish translation.

### Changed

- Updated CI/CD workflow so that the ci step depends on the deploy step.

## [v19.1.9](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.9) - 2026-05-23

### Added

- Added locale tracker per guild.

## [v19.1.8](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.8) - 2026-05-23

### Added

- Adds loading spinners when admin dashboard filter changes.

## [v19.1.7](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.7) - 2026-05-23

### Added

- Most active guild per languages analytics on the admin dashboard.

## [v19.1.6](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.6) - 2026-05-22

### Added

- Adds an `active` column to guilds to filter them out of tasks.

## [v19.1.5](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.5) - 2026-05-22

### Added

- Added playgroup live text to i18n system.
- Use user's locale for ephemeral message translations.

## [v19.1.4](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.4) - 2026-05-22

### Added

- Adds support for Portuguese locale.

### Changed

- Added i18n to error messages.

## [v19.1.3](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.3) - 2026-05-22

### Changed

- Replaced SQLAlchemy `.in_(list)` predicates with PostgreSQL `= ANY(:array)` binds via a new `any_of()` helper, so the Datadog APM SQL obfuscator can parse the captured statements instead of tagging them as `Non-parsable SQL query`.

## [v19.1.2](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.2) - 2026-05-22

### Added

- Log pipeline processor to categorize ECS tasks by container.
- Additional logging for admin dashboard authentication.
- Trace configuration to avoid traces with resource_name being empty.

## [v19.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.1) - 2026-05-21

### Fixed

- Fixes a bug in the deployment script due to stage/prod deployments.

## [v19.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v19.1.0) - 2026-05-21

### Added

- Adds a Admin Dashboard for system wide analytics and management.

## [v19.0.3](https://github.com/lexicalunit/spellbot/releases/tag/v19.0.3) - 2026-05-21

### Changed

- Updated integration documentation.

### Removed

- Removed asgiref dependency.

## [v19.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v19.0.2) - 2026-05-21

### Fixed

- Fixed a number of typos and documentation issues.

## [v19.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v19.0.1) - 2026-05-21

### Changed

- Security headers for the website.
- Updated dependencies.
- Refactor branding configuration.
- Increased test coverage.
- More DB related o11y alerts and dashboard improvements.

## [v19.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v19.0.0) - 2026-05-20

### Changed

- Updated to python 3.14.

### Added

- Support for i18n in bot responses.
- Integrate with Crowdin for translations.
- Dependabot config for bundler and terraform.
- Adds CI/CD validation for terraform code.

## [v18.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.10.0) - 2026-05-19

### Added

- Added support for preferred locale based on the Discord server when creating Convoke games.

### Changed

- Small change to the way we hit the Convoke API.
- Updated dependencies.

## [v18.9.4](https://github.com/lexicalunit/spellbot/releases/tag/v18.9.4) - 2026-05-18

### Added

- Adds a "Unique Players per Channel" chart to the analytics page.

## [v18.9.3](https://github.com/lexicalunit/spellbot/releases/tag/v18.9.3) - 2026-05-14

### Changed

- Added graceful degradation for analytics page when Chart.js fails to load.
- Added unit tests for the table stream integration.
- Stack returning players on top of new players in the analytics page.
- Added day and hour histograms to the analytics page.
- Adds more data to the server analytics page.

## [v18.9.2](https://github.com/lexicalunit/spellbot/releases/tag/v18.9.2) - 2026-05-14

### Changed

- On deploy, skip docker push if the image sha already exists in the repository.
- Reduce complexity in terraform code. Also use modules for prod/stage deployments.
- Better factored web API code.

## [v18.9.1](https://github.com/lexicalunit/spellbot/releases/tag/v18.9.1) - 2026-05-13

### Fixed

- Fix the italic message formatting for Playgroup Live LFG embed.

## [v18.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.9.0) - 2026-05-13

### Added

- A link to the version history from the status page.
- Support for Playgroup Live!

### Fixed

- Fixed a bug in the cleanup-ecr.sh script that prevented it from filtering images by date properly.

### Changed

- More DRY operations code.

## [v18.8.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.8.0) - 2026-05-12

### Changed

- Updated dependencies and general maintenance.
- Refactor to use async database sessions.

## [v18.7.2](https://github.com/lexicalunit/spellbot/releases/tag/v18.7.2) - 2026-05-12

### Changed

- Updated dependencies.
- Configure dependabot to avoid supply chain attacks.
- Use Dockerfile base image with uv baked in.
- Added database pool size configurations.
- POSIX compliant changes for scripts used in docker images.
- Update syrupy requirement to new version scheme: 2026.4.6.
- Remove unused supervisor dependency and code related to it.
- Better error handling when retrying integration endpoints.

## [v18.7.1](https://github.com/lexicalunit/spellbot/releases/tag/v18.7.1) - 2026-05-11

### Changed

- Add EDHLAB API Key to AWS Secrets Manager.
- Update urllib3 to 2.7.0 to fix a security vulnerability.

## [v18.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.7.0) - 2026-05-10

### Added

- Support for EDHLAB!

### Changed

- Moved `jump_link()` into `PostData`.

## [v18.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.6.0) - 2026-05-08

### Changed

- Moved images to the website, rather than using GitHub Issues as a CDN.

### Added

- Added a JSON status page.
- Added a docs Makefile for easier local development.

## [v18.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.5.0) - 2026-05-08

### Added

- Show discord status in our status page.

### Changed

- Refactor all models to have dataclass views.
- Refactor all service layers to be stateless.
- Updated dependencies.
- Updated docs/ README for better ruby startup instructions.

## [v18.4.12](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.12) - 2026-04-22

### Changed

- Walk ancestor spans to ignore discord server errors for all traces.

## [v18.4.11](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.11) - 2026-04-22

### Changed

- Ignore discord server errors 503 and alert on too many of them.

## [v18.4.10](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.10) - 2026-04-22

### Changed

- Ignore ALREADY_ACKNOWLEDGED_CODE error spans.

## [v18.4.9](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.9) - 2026-04-22

### Changed

- Updated dependencies.
- Building a useful performance dashboard on datadog.
- Removed trace span from retry helper.

## [v18.4.8](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.8) - 2026-04-21

### Changed

- Handle trace errors in update operations.
- Some small refactoring of `_foo()` style functions.

## [v18.4.7](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.7) - 2026-04-21

### Changed

- Handle trace errors in the operations retry() function too.

## [v18.4.6](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.6) - 2026-04-20

### Changed

- Don't treat 404 on defer interaction or 403 on delete message as errors in traces.

## [v18.4.5](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.5) - 2026-04-20

### Fixed

- Reverting the caching changes for now.

## [v18.4.4](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.4) - 2026-04-20

### Changed

- Less noisy datadog monitors.
- Updated dependencies.
- Stronger caching for guilds and channels.

## [v18.4.3](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.3) - 2026-04-20

### Added

- Adds monitoring for APM trace errors.

### Changed

- Updated dependencies.
- Ignore NO_MUTUAL_GUILDS error code for user DMs.

## [v18.4.2](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.2) - 2026-04-20

### Changed

- Allow `/api/game/{game}/record` to accept user ids or user names in the payload.

## [v18.4.1](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.1) - 2026-04-08

### Fixed

- Fix handing of "PRECON" enum for Convoke API.

## [v18.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.4.0) - 2026-04-08

### Added

- Support for Convoke's "Precon" bracket level.

### Changed

- Updated dependencies.

## [v18.3.2](https://github.com/lexicalunit/spellbot/releases/tag/v18.3.2) - 2026-04-02

### Changed

- Slightly more strict check for guild membership.

## [v18.3.1](https://github.com/lexicalunit/spellbot/releases/tag/v18.3.1) - 2026-04-02

### Changed

- Use guild membership information to filter analytics user lists.

## [v18.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.3.0) - 2026-04-02

### Added

- Adds a `/user_info` command for moderators and admins.

## [v18.2.17](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.17) - 2026-04-01

### Changed

- Updated dependencies.
- Cleaning up .env.example, DOCKER.md, and adding a docker-compose.yml.

## [v18.2.16](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.16) - 2026-03-15

### Changed

- Deduplicated analytics API calls.
- Merged unique players and monthly active users into active players.
- Updated test coverage to 100%.

## [v18.2.15](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.15) - 2026-03-15

### Changed

- Improved the analytics page to include more data and be more responsive.

## [v18.2.14](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.14) - 2026-03-14

### Added

- Adds logo for Women+ In Magic.

### Fixed

- Fixed a bug in safe_followup_channel the bot could lose track of messages due to a 503 error,
  thanks to @todolist411 for the bug report!

### Changed

- Updated dependencies.

## [v18.2.13](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.13) - 2026-03-06

### Changed

- Updated dependencies.

## [v18.2.12](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.12) - 2026-03-03

### Changed

- Updated dependencies.

## [v18.2.11](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.11) - 2026-03-02

### Fixed

- Fixed whitespace issues in conf files.

## [v18.2.10](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.10) - 2026-03-02

### Changed

- Updated dependencies.

## [v18.2.9](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.9) - 2026-02-26

### Changed

- Removes trace spans from most on_message calls.

## [v18.2.8](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.8) - 2026-02-26

### Changed

- Only trace interesting on_message events.

## [v18.2.7](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.7) - 2026-02-26

### Changed

- Improve datadog metrics by unifying span naming and adding more context.

## [v18.2.6](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.6) - 2026-02-25

### Fixed

- Fixed a race condition that can happen after running /forget_channel.

## [v18.2.5](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.5) - 2026-02-23

### Fixed

- Fixed analytics page responsiveness.

### Added

- Added a demo analytics page to the repo.

## [v18.2.4](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.4) - 2026-02-21

### Fixed

- Fixes memory leaks in redis related code.

### Removed

- Removes the "bad user" feature.

## [v18.2.3](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.3) - 2026-02-19

### Fixed

- Fixed bot owner override str vs int comparison.

## [v18.2.2](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.2) - 2026-02-19

### Changed

- Bot owner override to allow for debugging in production.

## [v18.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.1) - 2026-02-19

### Changed

- Updated aws secrets for prod and stage.
- Change analytics link timeout to 15 minutes.

## [v18.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.2.0) - 2026-02-19

### Added

- Adds an /analytics command for server admins.

## [v18.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.1.0) - 2026-02-14

### Added

- Adds a SpellTable option, but this works like other game services that require players to create the game themselves.

## [v18.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v18.0.0) - 2026-02-12

### Removed

- Removed SpellTable support.
- Removed unused "notifications" support.

## [v17.11.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.11.0) - 2026-02-11

### Added

- Added a `/start` command to start a pending game immediately.

### Fixed

- Fixed an issue with Mythic Track pins not being sent to Convoke properly.

## [v17.10.4](https://github.com/lexicalunit/spellbot/releases/tag/v17.10.4) - 2026-02-05

## Changed

- Fixed the ECS deployment script when desired task count is 0.
- Adjust how pins are sent to Convoke.

## [v17.10.3](https://github.com/lexicalunit/spellbot/releases/tag/v17.10.3) - 2026-02-05

### Changed

- Updated dependencies.

### Added

- More emojis in the messages that SpellBot sends.
- Send additional data to Convoke when creating games.

## [v17.10.2](https://github.com/lexicalunit/spellbot/releases/tag/v17.10.2) - 2026-02-04

### Changed

- Updated dependencies.
- Adds google analytics to the website.
- Updates gunicorn workers to 4 for prod and 1 for other environments.

## [v17.10.1](https://github.com/lexicalunit/spellbot/releases/tag/v17.10.1) - 2026-01-25

### Fixed

- Fixed some edge case bugs with deleted games and user queues.

## [v17.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.10.0) - 2026-01-22

### Added

- Adds a `/expire_games` admin command to manually expire all inactive games on a server.

## [v17.9.1](https://github.com/lexicalunit/spellbot/releases/tag/v17.9.1) - 2026-01-21

### Changed

- Updated spellbot.png.

## [v17.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.9.0) - 2026-01-21

### Changed

- Updated icons.

### Added

- Added discordPlayers to Convoke game creation.

## [v17.8.4](https://github.com/lexicalunit/spellbot/releases/tag/v17.8.4) - 2026-01-19

### Fixed

- Fixes bracket support for Convoke created games.

## [v17.8.3](https://github.com/lexicalunit/spellbot/releases/tag/v17.8.3) - 2026-01-19

### Changed

- Test suite now has 100% coverage.
- Updated APP_DESCRIPTION.md.
- Fixed a typo in a message.
- Fixed bugs in the Convoke integration.
- Added discordChannel and discordGuild to the Convoke integration.
- Previous versions of v.17.8.x have been yanked.

## [v17.7.8](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.8) - 2026-01-16

### Changed

- Change how patreon and shard status tasks are run, so they start faster.

## [v17.7.7](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.7) - 2026-01-16

### Fixed

- Make sure to paginate through all Patreon data.

## [v17.7.6](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.6) - 2026-01-16

### Fixed

- Fixed an issue with Patreon integration.

## [v17.7.5](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.5) - 2026-01-15

### Changed

- Made Convoke the default game service. This won't affect any current settings.

## [v17.7.4](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.4) - 2026-01-15

### Changed

- Improved shard health check to be more accurate.

## [v17.7.3](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.3) - 2026-01-15

### Changed

- Shard status task now starts immediately on cog load.

## [v17.7.2](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.2) - 2026-01-15

### Added

- Version info and link to bsky to status page.

## [v17.7.1](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.1) - 2026-01-14

### Fixed

- Fixed issues with supporter emojis not always showing up.

## [v17.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.7.0) - 2026-01-13

### Added

- Added link to status page from main page and README.md.
- Special emojis for bot owner and supporters in game embeds.

## [v17.6.3](https://github.com/lexicalunit/spellbot/releases/tag/v17.6.3) - 2026-01-12

### Fixed

- Fixed a bug in one of the unit tests.

## [v17.6.2](https://github.com/lexicalunit/spellbot/releases/tag/v17.6.2) - 2026-01-12

### Added

- Added some more observability to shard status code paths.

## [v17.6.1](https://github.com/lexicalunit/spellbot/releases/tag/v17.6.1) - 2026-01-12

### Added

- API docs for /status endpoint.
- Actual redirect from https://spellbot.io/status to https://prod.app.spellbot.io/status.
- Better tracking of shard count.

## [v17.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.6.0) - 2026-01-12

### Added

- Added a status page at https://spellbot.io/status.

## [v17.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.5.0) - 2026-01-07

### Changed

- Updated dependencies.

### Added

- Expire inactive notifications after 45 minutes.
- Added support for Girudo as a game service!

## [v17.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.4.0) - 2026-01-06

### Added

- Added the `DELETE /api/notification/:id` API to delete notifications.

## [v17.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.3.0) - 2025-12-28

### Added

- Added Horde Magic as a game format.
- Added support for up to 10 players in a game (up to the limit supported by the game service).

## [v17.2.6](https://github.com/lexicalunit/spellbot/releases/tag/v17.2.6) - 2025-12-16

### Added

- Added `role` ping support to the external game notification API.

## [v17.2.5](https://github.com/lexicalunit/spellbot/releases/tag/v17.2.5) - 2025-12-16

### Added

- Added Convoke icons and thumbnails for Convoke.

## [v17.2.4](https://github.com/lexicalunit/spellbot/releases/tag/v17.2.4) - 2025-12-12

### Added

- Added documentation about token scopes to API documentation.

### Changed

- Added BOT_TOKEN to spellapi task definition.
- Added 404 status code to retry ignore list.
- Use the `url` parameter from Convoke API response directly.

## [v17.2.3](https://github.com/lexicalunit/spellbot/releases/tag/v17.2.3) - 2025-12-06

### Added

- Adds scopes to API tokens.

## [v17.2.2](https://github.com/lexicalunit/spellbot/releases/tag/v17.2.2) - 2025-12-06

### Added

- Adds notes to the tokens table for my reference.

## [v17.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v17.2.1) - 2025-12-06

### Added

- Supports updating external notifications.

## [v17.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.2.0) - 2025-12-05

### Added

- Supports generating notifications in Discord from games created by external services.

## [v17.1.4](https://github.com/lexicalunit/spellbot/releases/tag/v17.1.4) - 2025-11-19

### Changed

- Allow mentions in "extra" notes.

## [v17.1.3](https://github.com/lexicalunit/spellbot/releases/tag/v17.1.3) - 2025-11-18

### Added

- Support for no-password lobbies on convoke.

## [v17.1.2](https://github.com/lexicalunit/spellbot/releases/tag/v17.1.2) - 2025-11-18

### Fixed

- Fix issue with convoke password generation.

## [v17.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v17.1.1) - 2025-11-18

### Fixed

- Fix issue with patreon sync.
- Fix issue with convoke game creation.

## [v17.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.1.0) - 2025-11-18

### Added

- Support for convoke.games!

## [v17.0.7](https://github.com/lexicalunit/spellbot/releases/tag/v17.0.7) - 2025-11-07

### Changed

- Change ecr retention, add a script to cleanup old images manually.

## [v17.0.6](https://github.com/lexicalunit/spellbot/releases/tag/v17.0.6) - 2025-11-07

### Changed

- Revert GunicornUVLoopWebWorker, go back to GunicornWebWorker for now.

## [v17.0.5](https://github.com/lexicalunit/spellbot/releases/tag/v17.0.5) - 2025-11-07

### Changed

- Updated dependencies.
- Added tf settings.

## [v17.0.4](https://github.com/lexicalunit/spellbot/releases/tag/v17.0.4) - 2025-11-06

### Added

- Support for connecting your Patreon account to SpellBot.

## [v17.0.3](https://github.com/lexicalunit/spellbot/releases/tag/v17.0.3) - 2025-10-09

### Changed

- Updated dependencies.
- Updated server list.

### Added

- Support for convoke.games (to be released soon).

## [v17.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v17.0.2) - 2025-09-24

### Fixed

- Fixed a typo in the output of `/award add` which said that `/set awards` is a command.

### Changed

- Refactored code to workaround a bug with `ddtrace.wrap()` and `discord.Role` arguments.
- Updated code formatting to use COM812. This might cause issues in the future. Fingers crossed.
- Updates to SERVICES.md documentation.
- Updated codebase tests to check for future annotations in cog files.

## [v17.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v17.0.1) - 2025-09-23

### Fixed

- Fixed an issue where the join/leave buttons were not removed from started games.

### Changed

- Refactored game embed generated code.

## [v17.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v17.0.0) - 2025-09-23

### Fixed

- Fixed an issue with `/score` causing a 500 http error due to locales.

### Changed

- Added icons to bracket levels.
- Updated dependencies.

### Removed

- Removed unused code related to game points, score, and elo.

## [v16.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v16.4.0) - 2025-09-21

### Changed

- Upgrade to python 3.13.
- Updated dependencies.
- Removed maximum versions for dependencies (rely on uv.lock instead).

## [v16.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v16.3.0) - 2025-09-21

### Added

- Added a SERVICES.md document to explain how to add support for a new game service.

### Fixed

- Fixed the .env.example file (incorrect variable names).
- Fixed the DOCKER.md documentation since splitting up the bot and API.
- Added a try .. finally to `db_session_manager()` to ensure we always end the session.
- Fixed a bug with TableStream game creation not using the correct auth token.

### Changed

- Changed the spelltable_link column to game_link, since it's not just for SpellTable.
- Using GunicornUVLoopWebWorker workers for the API now.
- Replaced deprecated `uvloop.install()` with a `asyncio.set_event_loop_policy()` call.
- Refactored `create_game_link()` for clarity.
- Refactored tablestream.py to remove aiohttp in favor of httpx.
- Updated dependencies.

### Deleted

- Removed old legacy scripts from database upgrade.
- Removed `ENABLE_SPELLTABLE` flag since it's no longer used.
- Deleted code related to spectator links since the feature is no longer supported.
- Removed dependency on aiohttp-retry.

## [v16.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v16.2.0) - 2025-09-17

### Fixed

- Fixed build exclusions.

## [v16.1.8](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.8) - 2025-09-16

### Changed

- Handle multiple bots running with some grace.
- Added a monitor for ecs running task desire count.

## [v16.1.7](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.7) - 2025-09-16

### Changed

- Ensure that the tag "env" is always set for logs.
- Terraform updates for monitors and infra resources.

## [v16.1.6](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.6) - 2025-09-16

### Changed

- Lower CloudWatch retention to reduce costs.
- Update dependencies.
- Use basic logging for development mode.

## [v16.1.5](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.5) - 2025-09-14

### Changed

- Better logging and tracing for spellbot rest api.

## [v16.1.4](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.4) - 2025-09-12

### Changed

- Tweaking some code to reduce the number of no-op database queries.

## [v16.1.3](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.3) - 2025-09-12

### Changed

- Add the status attribute to logs so the show up nicely in datadog.

## [v16.1.2](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.2) - 2025-09-10

### Changed

- Use redis for bad user cache since uptime is much longer on AWS.

## [v16.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.1) - 2025-09-08

### Changed

- Reduce the number of retries and sleeping between them for SpellTable.

## [v16.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v16.1.0) - 2025-09-08

### Changed

- Changed to JSON logging.
- Switch to alpine based docker image.

## [v16.0.4](https://github.com/lexicalunit/spellbot/releases/tag/v16.0.4) - 2025-09-07

### Fixed

- Workaround a weird issue with pylic that is blocking CI.

## [v16.0.3](https://github.com/lexicalunit/spellbot/releases/tag/v16.0.3) - 2025-09-07

### Fixed

- Fixed a build issue related to licenses configuration.

## [v16.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v16.0.2) - 2025-09-07

### Fixed

- Fixed a typo in the last patch.

## [v16.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v16.0.1) - 2025-09-07

### Changed

- Added link service to the game creation trace.

## [v16.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v16.0.0) - 2025-09-07

### Changed

- Deployment changed to AWS.
- Removed dependency on headless chrome for SpellTable game creation.

### Fixed

- Fixes a potential issue with rate limiting.

## [v15.6.6](https://github.com/lexicalunit/spellbot/releases/tag/v15.6.6) - 2025-08-24

### Changed

- Changed an error log to a warning log.

## [v15.6.5](https://github.com/lexicalunit/spellbot/releases/tag/v15.6.5) - 2025-08-20

### Changed

- Updated ddtrace.

## [v15.6.4](https://github.com/lexicalunit/spellbot/releases/tag/v15.6.4) - 2025-08-20

### Changed

- Much faster SpellTable game creation using cached page states and browser.
- Updated all dependencies, including an update to discord.py v2.6.0.

## [v15.6.3](https://github.com/lexicalunit/spellbot/releases/tag/v15.6.3) - 2025-08-19

### Changed

- Slightly longer timeout for SpellTable game creation.

## [v15.6.2](https://github.com/lexicalunit/spellbot/releases/tag/v15.6.2) - 2025-08-19

### Fixed

- Fixes for the CLI test suite.

## [v15.6.1](https://github.com/lexicalunit/spellbot/releases/tag/v15.6.1) - 2025-08-19

### Added

- Support for interactive chrome headless mode.

### Fixed

- Click the "Authorize" button when creating a SpellTable game.

## [v15.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v15.6.0) - 2025-08-12

### Added

- Adds support for blind games: Player names are hidden; blocked players are still respected.

## [v15.3.1](https://github.com/lexicalunit/spellbot/releases/tag/v15.3.1) - 2025-08-04

### Changed

- Updates to all dependencies.
- Ensure that we accept the privacy policy when creating SpellTable games.
- More robust click handling for Create Game button.

## [v15.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v15.3.0) - 2025-07-02

### Added

- Adds the `rules:` option to `/lfg` which lets users stipulate additional rules for their game.

## [v15.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v15.2.1) - 2025-07-02

### Fixed

- Case insensitive suggested voice channel category prefix comparison.

## [v15.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v15.2.0) - 2025-07-02

### Added

- Adds the ability to configure the "suggested voice channels" feature for your guild.
- Adds the `/set suggest_vc_category` command to set the category prefix for suggestions.
  - If the suggested vc category is set, that will toggle ON the suggestion feature.
  - If the suggested vc category is unset (set to ""), that will toggle OFF the feature.

## [v15.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v15.1.1) - 2025-05-25

### Fixed

- Fixes a bug related to games and created_at/updated_at times.

## [v15.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v15.1.0) - 2025-05-23

### Changed

- Update dependencies including an update to use psycopg version 3.

## [v15.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v15.0.1) - 2025-05-16

### Changed

- Only install Chromium deps for playwright.

## [v15.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v15.0.0) - 2025-05-16

### Changed

- Migrate from poetry to uv.
- Updated all dependencies.

## [v14.10.2](https://github.com/lexicalunit/spellbot/releases/tag/v14.10.2) - 2025-03-26

### Changed

- Updated all dependencies.

## [v14.10.1](https://github.com/lexicalunit/spellbot/releases/tag/v14.10.1) - 2025-03-19

### Changed

- Made `/rematch` work across channels in a guild.

## [v14.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.10.0) - 2025-03-09

### Added

- Added a `/rematch` command to create a new game with the same players.

## [v14.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.9.0) - 2025-03-02

### Added

- Notification support for when players track their games on Mythic Track.

## [v14.8.4](https://github.com/lexicalunit/spellbot/releases/tag/v14.8.4) - 2025-02-15

### Added

- Some tracking on when a user verifies their play pin.

## [v14.8.2](https://github.com/lexicalunit/spellbot/releases/tag/v14.8.2) - 2025-02-13

### Changed

- More color logos for various yearly events.
- Optimization: Check for rate limit when creating SpellTable games.
- Updated grafana snapshot.

## [v14.8.1](https://github.com/lexicalunit/spellbot/releases/tag/v14.8.1) - 2025-02-12

### Changed

- Reordered the options for `/lfg` to make brackets easier to get to by keyboard.

## [v14.8.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.8.0) - 2025-02-12

### Added

- Adds support to manually set the SpellTable format when creating the game.

## [v14.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.7.0) - 2025-02-12

### Added

- Adds setup command and documentation for Mythic Track integration.

## [v14.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.6.0) - 2025-02-11

### Added

- Adds support for the Commander Bracket system.

## [v14.5.1](https://github.com/lexicalunit/spellbot/releases/tag/v14.5.1) - 2025-02-02

### Fixed

- Fixed an issue with suggested voice channels not being the same per player.

### Changed

- Updated dependencies.

## [v14.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.5.0) - 2025-02-01

### Fixed

- Fixed SpellTable link generation by using an approach developed by @nathvnt (https://github.com/nathvnt). Thanks Nathan, you rock!

### Added

- Adds support for PIN code on game plays.
- Adds support for external app integrations.
- Adds REST API for verifying PIN codes.
- Adds support MythicTrack link and surfacing PIN to players.

## [v14.4.1](https://github.com/lexicalunit/spellbot/releases/tag/v14.4.1) - 2025-01-01

### Fixed

- Only suggest a vc if the game has started.

## [v14.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.4.0) - 2025-01-01

### Added

- Adds an field to embeds for the suggested voice channel.

## [v14.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.3.0) - 2025-01-01

### Changed

- Send user DMs in parallel to speed up things when a pod fires.

## [v14.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.2.0) - 2025-01-01

### Added

- Adds a feature to suggest voice channels (not configurable, beta only).

## [v14.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.1.0) - 2024-12-29

### Changed

- Updated dependencies.
- Factored game link details into a dataclass.
- Reintroduced guild specific critical section locks (rather than a global lock).

## [v14.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v14.0.0) - 2024-12-22

### Changed

- Updated dependencies.
- Delete the pending game when the last player leaves it.
- Cleaned up some code by reducing the number of cogs.

### Removed

- Removes the unfinished ELO and points confirmation code. This can be reintroduced in the future
  but it needs to be fully overhauled from its current state.

## [v13.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v13.0.1) - 2024-12-15

### Changed

- Changed twitter links to bluesky in readme.
- Updated dependencies.
- Comment out unreachable code for now, pending refactor of points/ELO

### Added

- Adds pytest-socket
- Adds coverage for `create_game_link`
- Adds coverage for voice channel creation helper function
- Adds coverage for table stream game objects

### Fixed

- Fixes typo in name of operation `safe_create_channel_invite`
- Fixes typo in the name of file `test_lfg_action.py`

## [v13.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v13.0.0) - 2024-11-30

### Added

- Adds support for Table Stream.

### Changed

- Updated all dependencies.

## [v12.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v12.0.0) - 2024-11-17

### Removed

- Removes mirrors.
- Disables ELO system until I can go back and rework it. Right now it is not ready to be used.

## [v11.6.2](https://github.com/lexicalunit/spellbot/releases/tag/v11.6.2) - 2024-11-17

### Added

- Adds some DB indexes to help with performance of some queries.

## [v11.6.1](https://github.com/lexicalunit/spellbot/releases/tag/v11.6.1) - 2024-11-17

### Added

- Adds some defensive code to the "I found a game for you" code for when Discord is having issues.

## [v11.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v11.6.0) - 2024-10-28

### Added

- Adds a documentation description for the game service option in `/lfg`.
- Adds the Pauper EDH format -- Thanks @camclark!

## [v11.5.2](https://github.com/lexicalunit/spellbot/releases/tag/v11.5.2) - 2024-10-21

### Added

- Begins to build out support for table-stream.com.

### Fixed

- Fixes the `service` option in the `/lfg` command, which broke in v11.5.0.

## [v11.5.1](https://github.com/lexicalunit/spellbot/releases/tag/v11.5.1) - 2024-10-17

### Added

- Adds the Archenemy format.
- Adds ordering config for game services.

### Changed

- Use the GameFormat repr for game format name in embeds.

## [v11.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v11.5.0) - 2024-10-16

### Changed

- Updated python dependencies.
- Adds cEDH format to the list of formats.
- Reorder the format list and customize the format titles better.

## [v11.4.1](https://github.com/lexicalunit/spellbot/releases/tag/v11.4.1) - 2024-10-03

### Added

- Added the Duel Commander format.

## [v11.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v11.4.0) - 2024-09-29

### Added

- Added support for higher quality audio voice channels.

## [v11.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v11.3.0) - 2024-08-07

### Added

- Added the oathbreaker format.

## [v11.2.3](https://github.com/lexicalunit/spellbot/releases/tag/v11.2.3) - 2024-07-07

### Fixed

- Fixes the embed description for non-spelltable games to not mention spelltable.

## [v11.2.2](https://github.com/lexicalunit/spellbot/releases/tag/v11.2.2) - 2024-07-04

### Fixed

- Fixes an issue with improper permissions when creating a game embed.

## [v11.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v11.2.1) - 2024-06-24

### Changed

- Updated python dependencies.

## [v11.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v11.2.0) - 2024-06-10

### Added

- Added a small call for support with links to patreon and ko-fi.

## [v11.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v11.1.0) - 2024-06-09

### Added

- Support for general notices.

### Changed

- Updated python dependencies.

## [v11.0.4](https://github.com/lexicalunit/spellbot/releases/tag/v11.0.4) - 2024-05-16

### Changed

- Updated python dependencies.
- More test coverage.

## [v11.0.3](https://github.com/lexicalunit/spellbot/releases/tag/v11.0.3) - 2024-05-08

### Fixed

- Fixed a typo in operations log for the defer operation.

### Changed

- Publish platform linux/amd64.
- Reduce complexity of Dockerfile.
- Reduce proliferation of Settings objects.
- Use **slots** in some classes to reduce memory usage.

## [v11.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v11.0.2) - 2024-05-02

### Added

- Interactive developer shell with database access.
- Adds cached user name to `/blocked` list.

## [v11.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v11.0.1) - 2024-04-30

### Added

- Improved test coverage.
- cEDH UK.
- Turbo Commander.
- Comunidad Española de cEDH.

### Removed

- Removed Playing with Power logo.

### Changed

- Updated grafana dashboard.
- Updated python dependencies.

### Fixed

- Fixed an issue with DB sessions in test code.
- Added permissions check for fetching channels.

## [v11.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v11.0.0) - 2024-04-11

### Changed

- Upgrade to python 3.12.

## [v10.3.7](https://github.com/lexicalunit/spellbot/releases/tag/v10.3.7) - 2024-04-04

### Added

- Trans Rights.
- MTG@Home server.
- Ban guild commands.

### Changed

- Updated servers list.
- Updated servers logos.
- Updated website CSS.

## [v10.3.6](https://github.com/lexicalunit/spellbot/releases/tag/v10.3.6) - 2024-04-03

### Fixed

- Database session management within the test suite.

### Added

- A script to automatically update server lists in README.md and docs/index.html.
- Special call outs for supporting servers.

### Changed

- Updates cEDH logo and link.
- Updated the screenshot in the README.md and docs/index.html files.
- Updated the list of servers.
- Updated the grafana snapshot.

## [v10.3.5](https://github.com/lexicalunit/spellbot/releases/tag/v10.3.5) - 2024-04-02

### Fixed

- Fixes the jump link for watched user notifications.

## [v10.3.4](https://github.com/lexicalunit/spellbot/releases/tag/v10.3.4) - 2024-04-02

### Changed

- 2 hour invite expiry for cross queue.

### Added

- More test coverage.

## [v10.3.3](https://github.com/lexicalunit/spellbot/releases/tag/v10.3.3) - 2024-04-01

### Fixed

- Fixes the jump link for cross-queue games.

## [v10.3.2](https://github.com/lexicalunit/spellbot/releases/tag/v10.3.2) - 2024-04-01

### Fixed

- Fixes `/lfg` in cross-queue channels so that it sees games created in the other channel.

## [v10.3.1](https://github.com/lexicalunit/spellbot/releases/tag/v10.3.1) - 2024-03-30

### Changed

- For channels with show_points and require_confirmation set to True, use win/loss/tie ranking.

### Fixed

- Fixes check for when a user can run the `/confirm` command.
- The reporting commands now properly update game posts.
- Don't ask players to confirm their game if it's already confirmed.

## [v10.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v10.3.0) - 2024-03-30

### Added

- More debugging and logging around the cross-queue feature.
- ELO support.

### Changed

- Add the game format to the "found you a game" embed posts.

## [v10.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v10.2.1) - 2024-03-24

### Fixed

- Fixed issue with SpellBot sending messages to users when they leave games.

### Changed

- Updated logo for command the cause.

## [v10.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v10.2.0) - 2024-03-22

### Fixed

- Fixed some issues with permissions handling.
- Much improved test coverage.

### Changed

- Updated dependencies.
- Global async lock on all activities that can cause users to join/leave games.
- Users can queue in multiple guilds at the same time now.
- Show Game ID in watched user notifications.

### Added

- Allow mods to set/confirm points for players for games.
- `/set voice_invite` in a channel to turn on/off creation of temp voice channel invites.
- Ability to mirror or link two channels, even on different guilds, together for cross-queue.
- An owner command to configure mirror settings.

## [v10.1.3](https://github.com/lexicalunit/spellbot/releases/tag/v10.1.3) - 2024-03-16

### Added

- Allow mods to set/confirm points for players for games.

## [v10.1.2](https://github.com/lexicalunit/spellbot/releases/tag/v10.1.2) - 2024-03-16

### Added

- Prevent users from joining a new game if reporting is still pending for their last game.
- Don't let users change their points after someone has confirmed them.
- Don't let users re-confirm something they've already confirmed.

## [v10.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v10.1.1) - 2024-03-16

### Fixed

- Fixed parameter name for the `/set default_service` command.

## [v10.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v10.1.0) - 2024-03-15

### Added

- Adds ability to select service for game creation (SpellTable, MTG Arena, etc...)

## [v10.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v10.0.0) - 2024-03-10

### Changed

- Updated dependencies.

### Removed

- Removed power level per player settings.

### Added

- Initial beta support for ELO ratings.

## [v9.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v9.7.0) - 2024-02-02

### Changed

- Changed some logging around expiring games.
- Always delete empty pending games when expiring them.

## [v9.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v9.6.0) - 2024-01-30

### Added

- Added the pre cons format.
- Added some more DD metrics collection around expiring games.

## [v9.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v9.5.0) - 2024-01-26

### Added

- Adds an Updated At field to pending games.
- Sets the embed color to gray, purple, and gold, depending on the game state.

## [v9.4.10](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.10) - 2024-01-23

### Changed

- Whenever the pending game clean task runs, also cleanup empty pending games.

## [v9.4.9](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.9) - 2024-01-15

### Added

- Added the planechase format.

## [v9.4.8](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.8) - 2024-01-14

### Changed

- Updated dependencies.
- Bug fix: Don't show join/leave buttons on games that have already started.

## [v9.4.7](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.7) - 2024-01-03

### Changed

- No changes.

## [v9.4.6](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.6) - 2024-01-03

### Changed

- Show player names on multiple lines.

## [v9.4.5](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.5) - 2024-01-01

### Added

- Adds player name in addition to player handle to game embed.
- Various dependency version updates.

## [v9.4.4](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.4) - 2023-12-11

### Added

- Adds CombatStep discord.
- Adds a manage_messages permission check to safe_delete_message.

## [v9.4.3](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.3) - 2023-11-26

### Changed

- Updates how user vs member is handled in application commands to avoid potential issue.

## [v9.4.2](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.2) - 2023-11-24

### Changed

- Dependency updates.

## [v9.4.1](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.1) - 2023-11-02

- Handle case when a user has no blocked users and runs the `/blocked` command.
- Update dev dependencies.
- Replace black with ruff format.

## [v9.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v9.4.0) - 2023-10-17

### Added

- Adds the `/default_format` command.
- Adds the `/blocked` command.

## [v9.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v9.3.0) - 2023-10-04

### Added

- Added some auditing to plays and blocks.

## [v9.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v9.2.0) - 2023-09-17

### Added

- A `/move_user` command.

## [v9.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v9.1.0) - 2023-09-04

### Added

- Support for a `/set channel_extra` command that adds extra message to game posts.

## [v9.0.5](https://github.com/lexicalunit/spellbot/releases/tag/v9.0.5) - 2023-09-03

### Changed

- Dependency updates.

### Fixed

- Small fix to user `is_waiting` to avoid possible race condition.

## [v9.0.4](https://github.com/lexicalunit/spellbot/releases/tag/v9.0.4) - 2023-08-10

### Changed

- Dependency updates.

## [v9.0.3](https://github.com/lexicalunit/spellbot/releases/tag/v9.0.3) - 2023-08-03

### Changed

- Dependency updates.
- Changes how leave game action works a bit to be more robust and use less queries.

## [v9.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v9.0.2) - 2023-07-19

### Fixed

- Fixes another bug in a multi-queue related query.

## [v9.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v9.0.1) - 2023-07-19

### Fixed

- Fixes a bug in a multi-queue related query.

## [v9.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v9.0.0) - 2023-07-19

### Added

- Support for queueing in up to five pending games at a time.

## [v8.11.13](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.13) - 2023-07-06

### Fixed

- Fixed the timeout length for `wait_until_ready()`, this was broken in v8.11.12.

## [v8.11.12](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.12) - 2023-07-06

### Added

- Less hacky solution for cancelling unfinished tasks in `wait_until_ready()`.

## [v8.11.11](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.11) - 2023-07-06

### Changed

- Disable debug logging for discord.state, it's too spammy.

## [v8.11.10](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.10) - 2023-07-06

### Added

- Proper handling for cancelling ready and resumed events.
- Debug logging for discord.state.
- Logging for when shards are ready.

## [v8.11.9](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.9) - 2023-07-06

### Added

- More defensive code around `permissions_for()` calls.

## [v8.11.8](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.8) - 2023-07-06

### Added

- Adds a workaround for client never getting the ready event and tasks not starting.

## [v8.11.7](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.7) - 2023-07-04

### Added

- Catch IndexErrors in admin pagination commands.
- Small tweak to SpellTable API interface to handle upstream timeout errors.

## [v8.11.6](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.6) - 2023-06-12

### Changed

- Updated all dependencies.

## [v8.11.5](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.5) - 2023-06-04

### Added

- More pride.

## [v8.11.4](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.4) - 2023-06-01

### Added

- More robust defensive coding around the leave button action.

## [v8.11.3](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.3) - 2023-05-26

### Added

- Check "manage_channels" permissions check before creating category channel.

## [v8.11.2](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.2) - 2023-05-19

### Added

- Added logic to guard against `interaction.original_message()` failures.

## [v8.11.1](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.1) - 2023-05-19

### Added

- Retry logic to all discord operations to combat ClientOSError issues.

## [v8.11.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.11.0) - 2023-04-26

### Removed

- Removed the creation of voice channel invite links since those now open in
  a browser rather than directly in the app.

### Changed

- Applied more linting and formatting rules from ruff.

### Added

- Automatically clean deleted channels when running the /channels command.

## [v8.10.1](https://github.com/lexicalunit/spellbot/releases/tag/v8.10.1) - 2023-04-19

### Fixed

- Fixed issue with command description length being over 100 characters.

## [v8.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.10.0) - 2023-04-19

### Added

- Adds support for placeholders in MOTD messages.

## [v8.9.4](https://github.com/lexicalunit/spellbot/releases/tag/v8.9.4) - 2023-04-19

### Changed

- More robust logic for role hierarchy comparison.

## [v8.9.3](https://github.com/lexicalunit/spellbot/releases/tag/v8.9.3) - 2023-04-19

### Changed

- Updated all dependencies.

## [v8.9.1](https://github.com/lexicalunit/spellbot/releases/tag/v8.9.1) - 2023-04-18

### Added

- Checks role hierarchy before attempting to manage roles.

## [v8.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.9.0) - 2023-02-02

### Added

- Adds an optional `ago` parameter to the `/top` command.

## [v8.8.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.8.0) - 2023-01-01

### Added

- Adds a `/top` command that gives you a top 10 list of players in a channel.

### Changed

- Updated all dependencies.

## [v8.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.7.0) - 2022-12-24

### Added

- Adds a detector for Discord message deletion, which is handled if it's a game.

## [v8.6.1](https://github.com/lexicalunit/spellbot/releases/tag/v8.6.1) - 2022-12-23

### Changed

- Update to discord.py v2.1.

## [v8.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.6.0) - 2022-12-23

### Added

- Adds admin command `/forget_channel` to forget about deleted channels.

### Changed

- Changed `/channels` to list the Discord Channel IDs for channels listed.
  These IDs can be used in the `/forget_channel` command to forget settings
  for a channel. For example if the channel has been deleted.
- Adds dependency on certifi rather directly (rather than thru requests).
- Fixed a number of pylint reported issues.
- Updates packaging and pylint versions.
- Mark pylint codebase test as skipped rather than commenting it out.

## [v8.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.5.0) - 2022-12-06

### Changed

- More detailed logs in send user error handling.
- Added the `!naughty` command for owners.

## [v8.4.1](https://github.com/lexicalunit/spellbot/releases/tag/v8.4.1) - 2022-12-02

### Changed

- Updated dependencies.

### Removed

- Removed isort and replaced with ruff.
- Removed passing of `loop` into SpellBot, discord.py ignores it anyway.
- Applied ruff import sorting to all files.

## [v8.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.4.0) - 2022-12-01

### Changed

- Changes from Bot to AutoShardedBot.

### Added

- Adds owner command: !stats.
- Added a process killer that check for bot readiness every 30 minutes.

## [v8.3.9](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.9) - 2022-11-25

### Fixed

- Fixed a bug in moderation role detection.

## [v8.3.8](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.8) - 2022-11-25

### Fixed

- Fixed a bug in metrics handling.

## [v8.3.7](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.7) - 2022-11-25

### Changed

- Log role name if not able to give a role because user is unknown.
- Fixed span context from interaction for discord.py 2.0.

## [v8.3.6](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.6) - 2022-11-25

### Changed

- Rename battle cruiser to one word.
- Cleaned up some code in reply/followup/send code in LFG action.
- Log unknown channel/message as warnings.

## [v8.3.5](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.5) - 2022-11-21

### Changed

- Changed how the bot and api are started by the supervisord process to avoid ddtrace errors.

## [v8.3.4](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.4) - 2022-11-20

### Added

- Adds EDH bc, low, mid, high, and max formats to /lfg format list.

## [v8.3.3](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.3) - 2022-11-16

### Added

- Adds a log for ready signal to help debug https://github.com/Rapptz/discord.py/issues/9074.

## [v8.3.2](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.2) - 2022-11-16

### Added

- Adds the ability to have multiple guild awards with the same count number. Each award with the same count number that applies to a player will be granted when they reach that play count.

### Changed

- Updated dependencies.
- Removed flake8 in favor of ruff, which is a lot faster.

## [v8.3.1](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.1) - 2022-11-02

### Fixed

- Fixed a bug in the last migration script.

## [v8.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.3.0) - 2022-11-02

### Fixed

- Fixed issue where sometimes points dropdown was shown even if "Show Points" if off.

### Changed

- Moved the "Show Points" setting to a per-channel config rather than per guild.

## [v8.2.3](https://github.com/lexicalunit/spellbot/releases/tag/v8.2.3) - 2022-10-28

### Fixed

- Workaround annoying datadog statsd errors at every startup.

## [v8.2.2](https://github.com/lexicalunit/spellbot/releases/tag/v8.2.2) - 2022-10-17

### Added

- Allow removal of users from the watch list by mention _or_ ID.

## [v8.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v8.2.1) - 2022-10-16

### Fixed

- Fixes a bug in the new award logic.

## [v8.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.2.0) - 2022-10-16

### Added

- Allow guild awards to be verified or unverifed only.

## [v8.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.1.0) - 2022-10-15

### Added

- Adds the `/set delete_expired setting:[True|False]` channel setting.

## [v8.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v8.0.2) - 2022-09-07

### Changed

- Custom "guild-only" handling for application commands.

## [v8.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v8.0.1) - 2022-08-19

### Fixed

- Removes support for Discord API proxy.
- Fixes toggle for show points setting.
- Fixes issue of views not being properly cleared on game posts.
- Fixes issue with expiring games.
- Fixes issue with interaction in `/game` command.
- Fixes bug in `upsert_request_objects()` when processing non-guild interactions.
- Fixes bug with permissions calculation due to discord.py patch.

## [v8.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v8.0.0) - 2022-07-28

### Changed

- Adds favicon to bot.spellbot.io.
- Bumps dependencies.
- Using discord.py 2.0 latest alpha release.

## [v7.12.5](https://github.com/lexicalunit/spellbot/releases/tag/v7.12.5) - 2022-06-19

### Changed

- Adds 1 second delay between voice channel deletion.

## [v7.12.4](https://github.com/lexicalunit/spellbot/releases/tag/v7.12.4) - 2022-03-05

### Changed

- Refactoring how user blocks work to ensure no one is placed in a game with someone they've blocked.

## [v7.12.3](https://github.com/lexicalunit/spellbot/releases/tag/v7.12.3) - 2022-02-22

### Changed

- Do not treat user errors as error traces in datadog.

## [v7.12.2](https://github.com/lexicalunit/spellbot/releases/tag/v7.12.2) - 2022-02-20

### Fixed

- Ensure that plays counts for awards are only counted on a per-server basis.

### Changed

- Updated outdated dependencies.
- Do not send exception metrics about user errors.

## [v7.12.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.12.1) - 2022-02-15

### Fixed

- Don't attempt to assign the `@everyone` role.

## [v7.12.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.12.0) - 2022-01-24

### Changed

- Adds workaround for recurring Discord rate limit issue.
- This issue seems to occur when /lfg, join, and leave commands take longer than expected.
- As such, always defer /lfg, join, and leave. This should allow more flexibility.
- However, this has the following knock-on consequences:
- Can't use hidden messages in /lfg.
- Many errors are now reported by sending a message to the user instead of to the channel.
- Until it can be fixed later, error reporting on role and DM failures is disabled.

## [v7.11.6](https://github.com/lexicalunit/spellbot/releases/tag/v7.11.6) - 2022-01-12

### Added

- More gay.

## [v7.11.5](https://github.com/lexicalunit/spellbot/releases/tag/v7.11.5) - 2022-01-10

### Fixed

- Ensure that `suppress` only pushes error metrics when an error is captured.

## [v7.11.4](https://github.com/lexicalunit/spellbot/releases/tag/v7.11.4) - 2022-01-10

### Changed

- Workaround slow interaction responses for `/lfg` command by posting game without buttons.

## [v7.11.3](https://github.com/lexicalunit/spellbot/releases/tag/v7.11.3) - 2022-01-10

### Fixed

- Fixes a massive performance issue when users `/lfg` with a friends list.

### Added

- Added root error status when an exception is suppressed in a Discord operation.
- Adds a fallback notification when we have an interaction failure.

## [v7.11.2](https://github.com/lexicalunit/spellbot/releases/tag/v7.11.2) - 2022-01-10

### Fixed

- Make metrics code a bit more robust in the face of errors.

## [v7.11.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.11.1) - 2022-01-09

### Fixed

- Ensures that users who have blocked each other can not be added to a game via friends.

## [v7.11.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.11.0) - 2021-12-31

### Added

- Allow "award" level to **remove** a role, rather than give a role to a player.

## [v7.10.11](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.11) - 2021-12-30

### Added

- Puts discord request metrics into their own service.
- Add HTTP request path to resource name in dd trace for discord spans.
- Capture DD_TRACE_ENABLED env var in settings an use to turn metrics on/off.

## [v7.10.10](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.10) - 2021-12-27

### Added

- Adds metrics patch for discord.py's HTTP requests.

## [v7.10.9](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.9) - 2021-12-27

### Added

- Flag users as bad if we get a 403 when trying to send a DM to them.
- Adds a lot more tracer tags for Discord operation functions.

## [v7.10.8](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.8) - 2021-12-27

### Changed

- Adds error info on the root span when an error happens in a child span.

### Added

- Adds a test to ensure we use non-relative imports in spellbot package.

## [v7.10.7](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.7) - 2021-12-21

### Changed

- Adds errors to tracer spans rather than using alerting events.

### Fixed

- Don't run verification on messages from SpellBot itself.
- Added some missing awaits in `ctx.defer(ignore=True)` calls in error handling code.

## [v7.10.6](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.6) - 2021-12-16

### Changed

- Leave button only works if you click it for the game you're in.
- The `/leave` command works globally to remove you from any game you're in.

## [v7.10.5](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.5) - 2021-12-15

### Changed

- Group datadog traces under an "interaction" operation and include on_message with commands.
- Add span context to each trace based on the discord interaction or message context.
- Attempt to shrink the docker container image size a bit.
- Break out the leave button and leave command traces.
- Avoid API calls to fetch messages by using `discord.PartialMessage`.
- Added detailed trace metrics for operations, lfg cog, and leave cog.

## [v7.10.4](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.4) - 2021-12-12

### Changed

- Group datadog traces under a "command" operation with multiple resources.
- Add datadog tracing to spellapi deployment.

## [v7.10.3](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.3) - 2021-12-11

### Fixed

- Fixes broken tasks cog.

## [v7.10.2](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.2) - 2021-12-11

### Changed

- Adds SpellBot version via DD_VERSION if metrics are configured.
- Use DD_SERVICE to identify the service name (spellbot or spellapi).
- Use DD_HOSTNAME to identify the DYNO (or localhost in development mode).

### Fixed

- Fixes a typo in the Dockerfile.

## [v7.10.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.10.1) - 2021-12-11

### Added

- APM and alerting metrics via DataDog integration.
- Automatically rollback database transaction when a task fails.

## [v7.9.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.9.1) - 2021-12-07

### Added

- Handle `/lfg` in a thread by informing the user that it's not supported.

### Changed

- Fill in the transparent center of the SpellBot avatar.

## [v7.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.9.0) - 2021-12-03

### Removed

- Completely remove pylint from project dependencies just to make it totally clear
  that no source code from pylint nor any modules are being used within SpellBot.
  Tests using pylint will now require that you've installed it on your own.

### Added

- Adds publishing to docker hub as part of publish script.
- Admins can set the preferred voice category name prefix for created voice channels
  on a per-channel basis.

## [v7.8.4](https://github.com/lexicalunit/spellbot/releases/tag/v7.8.4) - 2021-11-28

### Changed

- Ensure that only non-deleted games are selected for inactivity.

## [v7.8.3](https://github.com/lexicalunit/spellbot/releases/tag/v7.8.3) - 2021-11-28

### Changed

- Generate previous and next page buttons' href values rather than use onclick.

## [v7.8.2](https://github.com/lexicalunit/spellbot/releases/tag/v7.8.2) - 2021-11-28

### Changed

- Updates some test snapshots.

## [v7.8.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.8.1) - 2021-11-28

### Changed

- Prevent page jumping to top before redirect.

## [v7.8.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.8.0) - 2021-11-28

### Changed

- Smaller page size on play records pages.
- Use browser's locale when humanizing timestamps.

## [v7.7.3](https://github.com/lexicalunit/spellbot/releases/tag/v7.7.3) - 2021-11-27

### Changed

- Adds an index to optimize records matching.
- Removes useless sorting in records subquery.
- Rearranges records subquery to better inform query optimizer.
- Removes needless guild and channel fetch from records query.
- Refactors channel records query to avoid duplicate seq scans.

## [v7.7.2](https://github.com/lexicalunit/spellbot/releases/tag/v7.7.2) - 2021-11-26

### Changed

- Undo previous SQL optimization, it actually was not needed.

## [v7.7.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.7.1) - 2021-11-26

### Changed

- Small SQL optimization to `/score` record page generation.

## [v7.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.7.0) - 2021-11-26

### Changed

- Soft delete games when they expire instead of actually deleting them.

## [v7.6.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.6.1) - 2021-11-25

### Fixed

- Small fix to the way pagination work in game history pages.

## [v7.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.6.0) - 2021-11-25

### Removed

- Removed `!command` CTA to use slash commands and legacy prefix logic.

## [v7.5.2](https://github.com/lexicalunit/spellbot/releases/tag/v7.5.2) - 2021-11-23

### Changed

- Updates dependencies

## [v7.5.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.5.1) - 2021-11-22

### Fixed

- Fixes a missed cli unit test

## [v7.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.5.0) - 2021-11-22

### Changed

- Using `uvloop` as a drop in replacement for `asyncio` to improve speed.

## [v7.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.4.0) - 2021-11-18

### Added

- Adds `/power :level` command to set your power level for a guild.

## [v7.3.3](https://github.com/lexicalunit/spellbot/releases/tag/v7.3.3) - 2021-11-18

### Fixed

- Fixes records view when users have `:` or `@` in their display names.

## [v7.3.2](https://github.com/lexicalunit/spellbot/releases/tag/v7.3.2) - 2021-11-12

### Fixed

- Fixes the `/setup` command when guild motd has been unset.

## [v7.3.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.3.1) - 2021-11-12

### Changed

- Made `message:` optional in `/set motd` and `/set channel_motd`.

### Fixed

- Handle user verification status within interactions instead of just messages.

## [v7.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.3.0) - 2021-11-10

### Added

- Adds `/set channel_motd` command to set channel message of the day.

## [v7.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.2.1) - 2021-11-09

### Changed

- Changed default branch name to main.

### Fixed

- Handle `name` property missing from guild, channel, or users.
- Handle upserts for guild, channel, and users more carefully.

## [v7.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.2.0) - 2021-11-06

### Added

- Adds the /game command for admins to create and start ad-hoc games.
- Adds voice channel and invite creation to the /game command.
- More test coverage.

### Changed

- Reduce the size of the `!lfg` CTA and delete it after 10 seconds.
- Adds some pyright config, remove mypy config.

### Fixed

- Ensure components are removed from expired games.
- Fix safari using table-cell display for td elements.
- Some css fixes for mobile.

## [v7.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.1.0) - 2021-11-01

### Added

- Adds the /verify and /unverify admin commands.
- Adds spectate link to watched user notifications.
- Adds game expiration after 45 minutes of inactivity.
- Message reply permission check in slash command CTA response.

### Fixed

- Workaround for wonky discord-interactions edit-origin failures.
- Fixes updated_at updates on games for user join/leave actions.
- Better sanity checking user input on the /info command.
- Safely handle the case where message xid was not set for a game.
- Fixes a spurious warning in test suite due to transaction rollback.

### Changed

- Dependency updates.
- Use the new spelltable.wizards.com domain for SpellTable links.

## [v7.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v7.0.1) - 2021-10-24

### Fixed

- Many bug fixes have been fixed after the were discovered when deploying SpellBot to production.

## [v7.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v7.0.0) - 2021-10-24

### Changed

- Complete rewrite of SpellBot to support the new Discord slash commands.

## [v6.1.4](https://github.com/lexicalunit/spellbot/releases/tag/v6.1.4) - 2021-06-15

### Fixed

- Fixes spectate urls since latest SpellTable update.

### Changed

- Dependency updates.

## [v6.1.3](https://github.com/lexicalunit/spellbot/releases/tag/v6.1.3) - 2021-06-02

### Fixed

- Handle not a number errors on `!spellbot awards` command.

## [v6.1.2](https://github.com/lexicalunit/spellbot/releases/tag/v6.1.2) - 2021-06-01

### Changed

- Give up on deleting voice channels that we don't have permissions for.

## [v6.1.1](https://github.com/lexicalunit/spellbot/releases/tag/v6.1.1) - 2021-06-01

### Fixed

- Fixes a bug in the `!report` command where the game url could be ambiguous.

## [v6.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v6.1.0) - 2021-06-01

### Added

- Added ability to ask for how many plays someone else has on a server.

## [v6.0.8](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.8) - 2021-05-20

### Changed

- Handle all exception classes in SpellTable API requests.
- Handle random CSV exceptions in processing of event data.

## [v6.0.7](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.7) - 2021-05-16

### Fixed

- Removed an unused import.

## [v6.0.6](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.6) - 2021-05-16

### Fixed

- Handle unhandled exceptions in background tasks so that the task doesn't die.

## [v6.0.5](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.5) - 2021-05-14

### Fixed

- Fixing a small mypy issue.

## [v6.0.4](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.4) - 2021-05-14

### Fixed

- Added more needed truncation for stored cached names.

### Added

- Adds SQL profiling: set environment `SPELLBOT_PROFILE=1` to enable.

## [v6.0.3](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.3) - 2021-05-13

### Fixed

- Fixes missing commit in voice channel cleanup.

## [v6.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.2) - 2021-05-13

### Added

- Adds some more logging to some tasks.
- More defensive code around SpellTable API calls.
- Permissions check on delete channel.

### Fixed

- Truncate user names at 50 characters.

## [v6.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.1) - 2021-05-11

### Fixed

- Fixes an isort issue.

## [v6.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v6.0.0) - 2021-05-11

### Removed

- Got rid of "active channels" entirely, use Discord permissions instead.

### Changed

- Refactoring commands to do less database work.
- Pass around a command context object instead of a bunch of random variables.

### Added

- Adding a separate build script to avoid accidental deploys.
- Adds `--use-feature=in-tree-build` to python builds to avoid deprecation warning.
- Adds exception handling for SpellTable API HTTP exceptions.

## [v5.31.6](https://github.com/lexicalunit/spellbot/releases/tag/v5.31.6) - 2021-05-10

### Changed

- Cleaning up the deploy.sh script a bit.

### Added

- Adds a couple more indexes on the games table to speed up some slow queries.

## [v5.31.5](https://github.com/lexicalunit/spellbot/releases/tag/v5.31.5) - 2021-05-09

### Changed

- A bit of refactoring to reduce db commits and clean some code up.

## [v5.31.4](https://github.com/lexicalunit/spellbot/releases/tag/v5.31.4) - 2021-05-08

### Fixed

- Fixes a bunch of bugs related to channel types.

## [v5.31.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.31.3) - 2021-05-08

### Fixed

- Fixes a bug in DM messaging.

## [v5.31.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.31.2) - 2021-05-08

### Fixed

- Fixes a bug where awards were not being given properly for games played.

## [v5.31.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.31.1) - 2021-05-08

### Fixed

- Fixes the !plays command so that it can work when you have plays in multiple servers.

## [v5.31.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.31.0) - 2021-05-08

### Added

- Adds the !plays command to see how many games you've played.

## [v5.30.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.30.0) - 2021-05-08

### Added

- Give user role awards when they reach the required play counts.

### Changed

- Changed force delete voice channel timeout to 5 hours from 7 hours.

## [v5.29.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.29.2) - 2021-05-06

### Changed

- Adds stringent permissions checking to code that fetches messages.
- Adds game's spelltable url to watched user notification.

## [v5.29.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.29.1) - 2021-05-06

### Changed

- Slightly more graceful handling of send DM failure when our bot is blocked.

## [v5.29.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.29.0) - 2021-05-06

### Added

- Automatically delete games from deleted channels and messages.

## [v5.28.10](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.10) - 2021-05-05

### Changed

- Adds stringent permissions checking to code that sends messages to channels.

## [v5.28.9](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.9) - 2021-05-05

### Changed

- Even more stringent permissions checking to make emoji reaciton code more robust.

## [v5.28.8](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.8) - 2021-05-05

### Changed

- Don't ignore any API errors as too many of these leads to API rate limiting.
- Check for permissions before trying to react with emojis.

## [v5.28.7](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.7) - 2021-05-02

### Fixed

- When a user is mentioned, make sure they're allowed read messages in that channel.

## [v5.28.6](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.6) - 2021-04-30

### Fixed

- Fixed some places where a commit was missing.

### Changed

- The "show links" configuration now also controls if you see the voice channel info.

## [v5.28.5](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.5) - 2021-04-28

### Changed

- Changed invite link expiration to 4 hours.

## [v5.28.4](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.4) - 2021-04-27

### Changed

- Reduced pop-in of "status: online" button on website.
- Changed invite link expiration to 24 hours.

## [v5.28.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.3) - 2021-04-21

### Fixed

- The implementation and API for roles and permissions in discord.py is absolute horseshit.

### Added

- Adds repeating awards, use % in front of the play count to indicate repeating award.
- Adds user tracking for awards.

## [v5.28.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.2) - 2021-04-20

### Fixed

- Fixing a bunch of bugs in how permissions and roles are calculated.

## [v5.28.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.1) - 2021-04-20

### Fixed

- Fixes a bug in how has_admin_perms is calculated.

## [v5.28.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.28.0) - 2021-04-20

### Added

- Adds configuration command for awards.

### Changed

- Allow bots to message SpellBot.
- Updates sqlalchemy.

## [v5.27.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.27.3) - 2021-04-08

### Changed

- Using caret-style version numbers in pyproject.toml to let dependabot know
  that it should try to keep production dependencies up to date.

## [v5.27.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.27.2) - 2021-04-07

### Added

- Updating to the latest version of discord.py
- Ignore .env files in tests

## [v5.27.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.27.1) - 2021-03-31

### Fixed

- Fixes postgres URI scheme for the API backend.
- Handle case where watched user note is too long.

### Added

- Adds historical tracking for `!game` invocations as well.

## [v5.27.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.27.0) - 2021-03-29

### Added

- Adds record keeping for historical game plays for users.

## [v5.26.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.26.0) - 2021-03-29

### Added

- Adds some event metrics instrumentation to discover if a feature is being used.

## [v5.25.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.25.3) - 2021-03-28

### Fixed

- Workaround for SQLAlchemy 1.4.x which removed support for the postgres:// URI scheme.

## [v5.25.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.25.2) - 2021-03-28

### Changed

- Updates to many dependencies.

## [v5.25.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.25.1) - 2021-03-15

### Fixed

- Fixed a bug in how block/unblock works with users that have spaces in name.

## [v5.25.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.25.0) - 2021-03-06

### Added

- Adds unverified-only channels for use by unverified users (and admins).
- New command to set unverified-only channels is `!spellbot unverified-only`.

## [v5.24.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.24.0) - 2021-03-06

### Added

- Added permissions error detection to the output of `!spellbot config`.

## [v5.23.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.23.0) - 2021-02-25

### Added

- Adds support to ban users.

## [v5.22.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.22.1) - 2021-02-23

### Fixed

- Filter out mentions in watch notes correctly.

## [v5.22.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.22.0) - 2021-02-22

### Added

- Adds notes for watched users.

## [v5.21.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.21.3) - 2021-02-21

### Fixed

- Don't overwrite channel cached_name with an empty string.

## [v5.21.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.21.2) - 2021-02-20

### Fixed

- Actually don't use mentions in game creation notes.

## [v5.21.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.21.1) - 2021-02-20

### Fixed

- Don't use mentions in game creation notes.

## [v5.21.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.21.0) - 2021-02-20

### Changed

- Pick up extra useless parameters to !lfg and use them as a creation note.

## [v5.20.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.20.2) - 2021-02-20

### Added

- Added an active guilds metric.

## [v5.20.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.20.1) - 2021-02-19

### Changed

- Adds some retry logic to SpellTable API call.

## [v5.20.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.20.0) - 2021-02-19

### Added

- Added new `!watch` and `!unwatch` commands that allows moderators to set up
  notifications for when a player enters a new game on their server.

## [v5.19.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.19.0) - 2021-02-19

### Added

- Added a new `!spellbot queue-time` command that allows admins to enable/disable
  average queue time details for the server or for specifically mentioned channels.

## [v5.18.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.18.0) - 2021-02-19

### Added

- Added ability to mention specific channels in `!spellbot tags` command to
  allow overrides for specific channels.

## [v5.17.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.17.1) - 2021-02-13

### Fixed

- Fixes a bug if you set the server prefix to something that a command starts with -- Thanks pongo!

### Changed

- Lots of dashboard cleanup including improvements to styles and login/logout flow.

## [v5.17.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.17.0) - 2021-01-28

### Added

- The `!game` command will now create voice channels if that's enabled for the server.
  And the new `!spellbot voice-category` command will define the category channel
  that these created voice channels will be put into. The default is to use the
  same category as the voice channels that are created by `!lfg`.

## [v5.16.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.16.0) - 2021-01-27

### Fixed

- Fixed the forwarding of environment variables in supervisord config.
- Fixed the API setup code path since subapps don't trigger events in fast api.
- Fixed the interaction between auto-verify channels and verification-required.

### Added

- Added a server logout to expire the http-only cookie.
- Introduces a logger tool for PlayEDH, just for debugging reasons.

### Changed

- Slightly better help message for some admin commands.
- Updates a number of dependencies -- Thanks dependabot!

## [v5.15.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.15.1) - 2021-01-22

### Changed

- Adds ninja blocks so you don't notify the user that you're blocking.

## [v5.15.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.15.0) - 2021-01-22

### Added

- Adds an initial WIP version of the SpellBot Dashboard.
- Adds !block and !unblock commands for users.

## [v5.14.4](https://github.com/lexicalunit/spellbot/releases/tag/v5.14.4) - 2021-01-15

### Fixed

- Fixes a bug in !power command use in DM.

### Changed

- Lots of dependencies have been updated to their latest -- Thanks dependabot!
- Updated some documentation about deployment.
- Adds some more logging to voice channel deletes.
- Adds a .dockerignore file to speed up docker builds.

## [v5.14.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.14.3) - 2020-12-16

### Changed

- Some updates to dependencies.

## [v5.14.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.14.2) - 2020-12-12

### Changed

- Use Python 3.9 in the docker container.

### Added

- Adds support for Python 3.9

## [v5.14.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.14.1) - 2020-12-10

### Fixed

- Fixes a bug that prevented SpellBot from responding to DMs.

## [v5.14.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.14.0) - 2020-12-09

### Added

- Adds ability to set auto-verification channels.

### Changed

- Change hover transition for add bot button on site.

## [v5.13.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.13.1) - 2020-12-06

### Changed

- Switch to Patreon for donations.

## [v5.13.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.13.0) - 2020-12-06

### Added

- Adds cached_name to channel settings.
- Adds created_at and updated_at to channel settings.

## [v5.12.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.12.0) - 2020-12-05

### Added

- Adds a last updated at column to user model.

### Fixed

- Update some Beautiful Jekyll CSS to work better across browsers.

## [v5.11.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.11.1) - 2020-12-04

### Fixed

- Also show spectator link in even orchestration commands.

## [v5.11.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.11.0) - 2020-12-04

### Removed

- Removes RSS feed from site.

### Added

- Adds GraphQL, security alerts, security policy, and badge.
- Allow servers to turn on a setting for showing spectator links.

### Changed

- Moves top.gg widget to navbar.
- Update to latest from beautiful-jekyll.

## [v5.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.10.0) - 2020-11-23

### Added

- Adds the `!spellbot toggle-verify` command that toggles the verification
  requirements for the channel that the command is ran within. Unverified users
  will be unable to use SpellBot in channels that require verification.
- Adds a `!verify` command that can be used to verify users mentioned.
- Adds an `!unverify` command that does the opposite of `!verify`.
- Adds a `!spellbot cmotd` command to set the channel message of the day.
- Adds a `!spellbot verify-message` command to set the not verified message for a channel.

### Changed

- The old `user_teams` table has been refactored into a generic `user_server_settings`
  that can contain any users settings related to a specific server, such as teams
  and verification status. The affected sql scripts have been updated.
- Use privileged members intents to find members by name.

## [v5.9.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.9.3) - 2020-11-18

### Changed

- Prefer to fill older games over newer games.

### Added

- Even more tests for higher code coverage.

## [v5.9.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.9.2) - 2020-11-18

### Added

- More tests for higher code coverage.

## [v5.9.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.9.1) - 2020-11-15

### Changed

- Server stats from all time instead of just the last five days.

## [v5.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.9.0) - 2020-11-15

### Added

- Adds a server stats command that can be expanded on in the future.

## [v5.8.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.8.3) - 2020-11-10

### Added

- More robust error handling when SpellBot tries to send messages to a channel.

## [v5.8.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.8.2) - 2020-11-10

### Fixed

- Game embeds now properly handle the case where the bot can not create a link.

## [v5.8.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.8.1) - 2020-11-08

### Changed

- Really old voice channels (more than 7 hours old) will be deleted even if
  there are still users in them.

## [v5.8.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.8.0) - 2020-11-05

### Added

- Adds settings for default game size on a per-channel basis.

## [v5.7.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.7.2) - 2020-11-01

### Added

- Automatically cleanup usage warnings sent to users after a brief period of time.

## [v5.7.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.7.1) - 2020-10-31

### Changed

- Refactor much of the codebase to use the member mention property.

### Added

- Adds a bunch of SQL scripts that can generate some interesting data sets.
- Adds a script to execute SQL scripts against a database to generate CSV files.
- Adds exception handling for Discord API Internal Server Errors.

## [v5.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.7.0) - 2020-10-27

### Added

- Adds name caching for servers.

## [v5.6.4](https://github.com/lexicalunit/spellbot/releases/tag/v5.6.4) - 2020-10-27

### Added

- Adds some more metrics.

## [v5.6.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.6.3) - 2020-10-27

### Changed

- Refactors background tasks code.

## [v5.6.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.6.2) - 2020-10-26

### Changed

- Updated poetry lock file to latest dependencies.

## [v5.6.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.6.1) - 2020-10-26

### Changed

- Updated aiohttp.

## [v5.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.6.0) - 2020-10-24

### Added

- Adds some notes about using a staging environment on heroku.
- Privacy settings for MOTD.
- Adds a warning for a very rare exception that I have observed happening.

## [v5.5.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.5.3) - 2020-10-24

### Fixed

- Ran into a production issue with SSL because aiohttp released a new version that
  had broken code due to variable shadowing: https://github.com/aio-libs/aiohttp/issues/5110
  The next patch version should have a fix but it's been 10 hours and they still
  having released a new version with the fix. I'm going to pin down all my production
  dependency versions to a specific version to avoid this in the future.

## [v5.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.5.0) - 2020-10-24

### Changed

- Use is\_() and isnot() to avoid spurious CodeFactor warnings.

### Added

- Adds support for a server wide message of the day setting.

## [v5.4.6](https://github.com/lexicalunit/spellbot/releases/tag/v5.4.6) - 2020-10-23

### Fixed

- Fixes an issue with metrics on PostgreSQL.

## [v5.4.5](https://github.com/lexicalunit/spellbot/releases/tag/v5.4.5) - 2020-10-23

### Added

- Adds some daily games created metrics.

## [v5.4.4](https://github.com/lexicalunit/spellbot/releases/tag/v5.4.4) - 2020-10-22

### Added

- Added some information to the game posts about how long till voice invites expire.

### Fixed

- Fixes an issue with session and game-creation locking where multiple users
  could all `!lfg` at the same time and the bot would treat each of them in
  sequence because of the game-creation lock, but it's view onto the database
  for each of those processes would be snapshotted to the same time. This could
  lead to a user's game seemingly being "stolen" out from under them.

## [v5.4.3](https://github.com/lexicalunit/spellbot/releases/tag/v5.4.3) - 2020-10-22

### Fixed

- Handle unexpected responses from the SpellTable API.

## [v5.4.2](https://github.com/lexicalunit/spellbot/releases/tag/v5.4.2) - 2020-10-22

### Changed

- Changes some warning errors to debug in the logs.
- Refactored how emoji reactions work.
- Average wait times based on games that started within the last hour.

## [v5.4.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.4.1) - 2020-10-19

### Added

- Adds a check for if the user is the owner of the guild and if so lets them
  run administrator commands without needing to have the role.
- Removes a bunch of `#pragma: no cover` directives to encourage me to add
  tests for this code. Most of it is not particular critical code that needs
  to be tested. For example: Fetching environment variables. But tests can and
  should be written for these things.

## [v5.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.4.0) - 2020-10-18

### Added

- Average wait time notifications for game posts.

### Removed

- Removes the "require avatars" feature for now... the solution to the problem
  that this feature was meant to solve requires a bit more thought.

### Fixed

- Fixes a small typo in readme/webpage.

## [v5.3.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.3.1) - 2020-10-18

### Added

- Also ignore user reactions for users without and avatar if avatars required is on.

## [v5.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.3.0) - 2020-10-18

### Added

- Adds an option to make user avatars required for a server.

## [v5.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v5.2.1) - 2020-10-18

### Fixed

- Handle UTF errors in attachment processing.

## [v5.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.2.0) - 2020-10-17

### Removed

- Removed the `!help` command, use `!spellbot help` instead.

### Fixed

- Fixed an old invite link to have the correct permissions bits.

### Changed

- Changed the logic around the expired games deletion background task to be more robust.
- Added more information to the description of game posts to help users understand.
- Ignore any `!help` messages, too many other bots use that command.

## [v5.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.1.0) - 2020-10-17

### Changed

- Don't completely delete expired game posts, just delete their content.

### Added

- Added the ability to @mention other players with lfg to create/find games with them.
- You can now !lfg when you're in a pending game to "look for N more" players.

### Removed

- Removed the `!find` command as it was confusing and not useful.

## [v5.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v5.0.0) - 2020-10-17

- New major version, no code changes.

## [v4.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.10.0) - 2020-10-16

### Added

- Adds voice channel overflow logic so that new categories get created automatically.

## [v4.9.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.9.0) - 2020-10-16

### Changed

- Use a nicer looking embed as the response to a game being found.
- Message not found warnings logs are now debug logs.

## [v4.8.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.8.0) - 2020-10-16

### Removed

- Removed warning logging for 403 Forbidden errors when sending messages to users.
  This occurs all the time due to users having DMs blocked except from friends.

### Added

- More tests to get coverage on data and operations back up to 100%.

### Changed

- Async locking was added to ensure that there is no interleaved processing
  as we handle commands or emoji reactions that can create games. This prevents
  cases where, for example, multiple voice channels are created for a single
  game. Or redundant but idempotent processing is done during game creation.

## [v4.7.5](https://github.com/lexicalunit/spellbot/releases/tag/v4.7.5) - 2020-10-15

### Fixed

- Workaround a concurrency issue with creating new voice channels.

## [v4.7.4](https://github.com/lexicalunit/spellbot/releases/tag/v4.7.4) - 2020-10-14

### Added

- Added 10 minutes of leeway for vacant voice channels before deleting them.

## [v4.7.3](https://github.com/lexicalunit/spellbot/releases/tag/v4.7.3) - 2020-10-14

### Fixed

- Use a more reliable way to check for vacant voice channels.

## [v4.7.2](https://github.com/lexicalunit/spellbot/releases/tag/v4.7.2) - 2020-10-14

### Fixed

- Delay background tasks start until after bot has connected to discord.

## [v4.7.1](https://github.com/lexicalunit/spellbot/releases/tag/v4.7.1) - 2020-10-14

### Changed

- Check for expired games every 2 minutes instead of 30 seconds.
- Update metrics on startup instead of after 1 hour of uptime.
- Clean up voice channels every 10 minutes instead of every 30 minutes.

## [v4.7.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.7.0) - 2020-10-14

### Added

- Adds created_at for users and servers

## [v4.6.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.6.0) - 2020-10-14

### Added

- Turn on or off the ability to use tags on your server.

## [v4.5.2](https://github.com/lexicalunit/spellbot/releases/tag/v4.5.2) - 2020-10-13

### Added

- More robust redis connection and error handling.

## [v4.5.1](https://github.com/lexicalunit/spellbot/releases/tag/v4.5.1) - 2020-10-13

### Removed

- Removes the /metrics endpoint in favor of using redis for metrics storage.

### Added

- Adds redis metrics support.

## [v4.5.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.5.0) - 2020-10-13

### Added

- Adds some documentation that you can set teams to none to delete them.
- Adds voice channel instant invites when voice channels are turned on.

## [v4.4.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.4.0) - 2020-10-12

### Added

- Puts created voice channels into a "SpellBot Voice Channels" category.

### Fixed

- Fixed check for Authorization header to fail with 403 if not present.

## [v4.3.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.3.0) - 2020-10-12

### Added

- Adds a /metrics endpoint that returns some metrics about the bot.

## [v4.2.1](https://github.com/lexicalunit/spellbot/releases/tag/v4.2.1) - 2020-10-12

### Fixed

- Fixes a small typo in the docstring for the !spellbot command.

### Added

- Adds checks to ensure that the documentation for admin subcommands is synced.
- Adds checks to ensure that the webpage documentation for is synced.

### Updated

- Updates some admin documentation on the webpage.

## [v4.2.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.2.0) - 2020-10-12

### Added

- Adds the ability to automatically create new voice channels for games.
- Adds automatic task to clean up any unused voice channels that were created.

## [v4.1.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.1.0) - 2020-09-22

### Added

- Adds the ability to turn off the !power command completely for your server.

## [v4.0.2](https://github.com/lexicalunit/spellbot/releases/tag/v4.0.2) - 2020-09-17

### Fixed

- Cleans up error handling for discord operations.

## [v4.0.1](https://github.com/lexicalunit/spellbot/releases/tag/v4.0.1) - 2020-09-10

### Added

- More error handling and additional details to existing logging.

### Changed

- Resolves codefactor.io issues.

## [v4.0.0](https://github.com/lexicalunit/spellbot/releases/tag/v4.0.0) - 2020-09-06

### Added

- Adds more emoji reactions to let users know when a command was processed.

### Removed

- Removes aliases as they were confusing and no one was seeming to use them.
- Removes unnecessary response from leave command.

## [v3.25.2](https://github.com/lexicalunit/spellbot/releases/tag/v3.25.2) - 2020-08-31

### Fixed

- Fixes a bug where started event games were getting culled with expired games.

## [v3.25.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.25.1) - 2020-08-29

### Added

- Allow admins to remove teams.

### Fixed

- Update game post when a user's power changes.

## [v3.25.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.25.0) - 2020-08-26

### Removed

- Removed the navbar brand element from the site navbar.

### Changed

- Update to latest from beautiful-jekyll.

### Added

- Adds whitespace check exclusion for problematic beautiful-jekyll sources.

## [v3.24.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.24.0) - 2020-08-25

### Removed

- Removes the all the invitation code paths, this code needs to be refactored.

### Changed

- Updated screenshots.

## [v3.23.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.23.0) - 2020-08-25

### Fixed

- Fixed the section headers in the !help response.

### Removed

- Removed the !queue command as it was half-baked. It could come back again
  but only after some refactoring in the !lfg code and when fully thought out.

## [v3.22.13](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.13) - 2020-08-25

### Changed

- More visible emoji so that users can actually see them in dark mode.

## [v3.22.12](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.12) - 2020-08-23

### Fixed

- The !team command is only be allowed in server channels, not in DMs.

## [v3.22.11](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.11) - 2020-08-22

### Added

- Adds special handling for when players do a !powerN command with no space.

## [v3.22.10](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.10) - 2020-08-22

### Added

- Added a check that player includes at least one person in their !report.

## [v3.22.9](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.9) - 2020-08-22

### Changed

- Allow incomplete reports.

## [v3.22.8](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.8) - 2020-08-22

### Fixed

- Fixed incorrect error message to !report command.

### Changed

- Less verbose response to !team command.

## [v3.22.7](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.7) - 2020-08-22

### Added

- Added tracking of a game's power level when it is started so we can get stats.

## [v3.22.6](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.6) - 2020-08-21

### Added

- Adds some logic to make sure that player with power 6 are never placed into a
  game with average power level 7 or higher, and vice versa.

## [v3.22.5](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.5) - 2020-08-21

### Fixed

- Ensure that team points are scoped to a single server.

## [v3.22.4](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.4) - 2020-08-21

### Fixed

- Make sure to show team points even if they're 0.

## [v3.22.3](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.3) - 2020-08-20

### Added

- Adds inline documentation for some of the new @command features.
- Adds ability to group commands together in the help usage.

## [v3.22.2](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.2) - 2020-08-20

### Changed

- Less verbose response to players using the !help command; now it uses emoji.
- Less verbose response to players using the !power command; now it uses emoji.

## [v3.22.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.1) - 2020-08-19

### Changed

- Updated to latest from beautiful-jekyll.

### Added

- Adds support for reporting on game ids like "#sb1234".
- Adds some cheeky responses to the !power command.

## [v3.22.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.22.0) - 2020-08-19

### Added

- Adds report verification for CommandFest style reports.
- Adds team points to the response of !points when used by an admin.

## [v3.21.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.21.0) - 2020-08-19

### Added

- Added a link to uptime robot dashboard from README.md.
- Adds CodeFactor integration and fixes a few issues found by CodeFactor.
- Adds !spellbot teams command to configure sever teams.
- Adds a !team command for users to get and set their team.
- Adds report verification for CommandFest style reports.
- Adds team points to the response of !points when used by an admin.

## [v3.20.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.20.1) - 2020-08-16

### Added

- Adds a created_at column to report table.

## [v3.20.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.20.0) - 2020-08-16

### Added

- Adds at !report command to report on finished games.

## [v3.19.5](https://github.com/lexicalunit/spellbot/releases/tag/v3.19.5) - 2020-08-15

### Added

- Added uptime badge to readme.
- Added vote link to about embed and help response.

## [v3.19.4](https://github.com/lexicalunit/spellbot/releases/tag/v3.19.4) - 2020-08-15

### Added

- Added configuration for hostname.

## [v3.19.3](https://github.com/lexicalunit/spellbot/releases/tag/v3.19.3) - 2020-08-15

### Fixed

- Fixed the HTTP server code.
- Fixed the order of when to start the hupper reloader in dev mode.

### Added

- Added command line arguments for HTTP port.

## [v3.19.2](https://github.com/lexicalunit/spellbot/releases/tag/v3.19.2) - 2020-08-15

- Disable HTTP server for now.

## [v3.19.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.19.1) - 2020-08-15

- Use PORT env for HTTP server port.

## [v3.19.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.19.0) - 2020-08-15

### Added

- Added a twitter follow link in the readme.
- Added a very simple HTTP server for checking uptime.

## [v3.18.3](https://github.com/lexicalunit/spellbot/releases/tag/v3.18.3) - 2020-08-15

### Added

- Added a CTA for using !spellbot help when a user tries to run a nonexistent command.

## [v3.18.2](https://github.com/lexicalunit/spellbot/releases/tag/v3.18.2) - 2020-08-15

### Changed

- Renamed the !join command to !find to avoid overlap with MEE6.

## [v3.18.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.18.1) - 2020-08-15

### Changed

- Updated to latest from beautiful-jekyll.
- Re-enabled cleanup task for expired pending games.
- When matching a player with power to a pending games, don't consider power-less games.

## [v3.18.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.18.0) - 2020-08-14

### Added

- Added the !power command and support for power level matching.

### Changed

- Added `apt-get update` to CI workflow.
- Using a newer version of Ubuntu for CI.

### Fixed

- Fixed the migrations test so that it actually uses the CI configured database.
- Fixed some typos in an old migration script.

## [v3.17.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.17.0) - 2020-08-12

### Added

- Link to docker hub published image.
- Online status badge from top.gg.
- Documentation for beautiful-jekyll.
- A top.gg widget to the site.
- Feedback section in the README.
- Added links privacy server setting.

## [v3.16.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.16.1) - 2020-08-09

### Removed

- Deleted the crufty about me page.
- Unused SpellTable logo.

### Changed

- Changed the site favicon to be a SpellBot icon instead of a SpellTable icon.
- Moves SpellBot specific CSS changes to the theme into its own file.
- Cropped SpellBot logo to content.

### Added

- Adds meta keywords to site.
- Adds a method for updating the site's beautiful-jekyll copy.
- Updated the site's theme and added some css tweaks like transitions.
- Added test to ensure no trailing whitespace and that we do file ending newlines.
- Some documentation for docker hub publishing.

## [v3.16.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.16.0) - 2020-08-07

### Changed

- Renamed and rephrased the Secrets section to an Ergonomics section.
- Changed link from SpellTable Patreon to SpellTable Discord server.

### Added

- Adds meta theme-color and meta og:site_name to front page.
- Adds a note about Administrator permissions to the Commands for Admins section of the front page.
- Spellbot will message in the channel when it does not have permission to adjust reactions.
- Added more tests to increase coverage.
- Added a section on the front page to ask for feedback.

## [v3.15.4](https://github.com/lexicalunit/spellbot/releases/tag/v3.15.4) - 2020-08-02

### Fixed

- Fixed a typo in a warning message string.

### Added

- Adds a clarification about role permissions to the front page.

### Changed

- Moves AsyncMock to module level.

## [v3.15.3](https://github.com/lexicalunit/spellbot/releases/tag/v3.15.3) - 2020-08-01

### Changed

- Refactors parts of the test suite into modules.

## [v3.15.2](https://github.com/lexicalunit/spellbot/releases/tag/v3.15.2) - 2020-08-01

### Added

- Added a cute 404 page image.

### Fixed

- Fixes an issue when exporting games associated with events.

## [v3.15.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.15.1) - 2020-07-31

### Changed

- Cleans up some css on the front page.
- Refactors test mocks into their own module.

### Added

- Adds link to game post for enqueue response.

## [v3.15.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.15.0) - 2020-07-31

### Added

- Support for google analytics tag manager.
- Adds some notes about the `SpellBot Admin` role and links to Discord
  documentation on role creation to both the readme (thanks to
  [@crookedneighbor](https://github.com/crookedneighbor)) and front page.
- Added message links when informing the player that they were added to a game so it's easier to
  find the post. Before you would have had to scroll up in history to find it manually.
- Added a markdown-lint configuration and made some small improvements to some markdown files.

### Changed

- Changed the colors of the add-bot and ko-fi buttons in the readme to match the front page.
- Updated dunamai dependency to 1.3.0.
- Changed twitter social link to the new @SpellBotIO twitter account.
- Updated isort dev dependency to 5.2.2.
- When trying to `!lfg` and you're already in a pending game, you will now automatically be
  removed from that game first, then your command will be processed as normal.
- When trying to react with a + to a game when you're already in a pending game, you will
  first be removed from your pending game and then added to that new game.

## [v3.14.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.14.0) - 2020-07-30

### Removed

- Removes the unused pydantic dependency.

### Added

- Adds some much nicer buttons and logos to the front page.
- Adds an admin-only `!queue` command for on-demand events.

## [v3.13.9](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.9) - 2020-07-29

### Fixed

- Workaround over-eager caching of embed thumbnail images by discord.

## [v3.13.8](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.8) - 2020-07-29

### Added

- Added a longer meta description for the front page.
- Added FB OpenGraph and Twitter Summary cards back into the header.

### Changed

- Use the phrase "the Discord bot" instead of "a Discord bot".
- Use the size title for the front page.
- Enabled mypy analysis for pytest since version 6.0.0 now supports it!
- Moved tox and pytest configuration into pyproject.toml.
- Moved flake8 configuration into .flak8 so that I could delete tox.ini.

### Fixed

- Fixes a spelling error on the front page.
- Fixes the screenshot borders on the front page.

## [v3.13.7](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.7) - 2020-07-29

### Changed

- Updates the screenshots in the readme and front page.

### Fixed

- Fixes some broken markdown syntax in the response to `!help`.

## [v3.13.6](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.6) - 2020-07-29

### Fixed

- Fixes an issue where users might react with + to a game but not be able to join it, but also not be able to !leave any games either.

## [v3.13.5](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.5) - 2020-07-29

### Changed

- Updates the logo to be something different than exactly what SpellTable uses to avoid confusion.
- Rewrites some copy on the front page.

## [v3.13.4](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.4) - 2020-07-29

### Changed

- Don't allow admins to lock themselves out of using SpellBot by setting invalid channels.
- Allow admins to set the bot to operate within all channels.
- Better communication about warnings and errors when using the `!spellbot channels` command.

## [v3.13.3](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.3) - 2020-07-28

### Added

- Adds #BLM donation link to front page.
- Removes some information from the !about embed that is just clutter.
- Disables auto-embed links for responses to admin when games are created.

## [v3.13.2](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.2) - 2020-07-28

### Fixed

- Adds logic to handle the error when a user appears in multiple pairings in an event.

## [v3.13.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.1) - 2020-07-28

### Changed

- Makes the navbar easier to read, especially the hamburger menu icon.
- Adds a neat border to the screenshot images.
- Beautify the index.html file and fix the broken links in the contributing section.

## [v3.13.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.13.0) - 2020-07-28

### Added

- Added a webpage for SpellBot: spellbot.io.
- Adds an invite link to the !about embed and !help response.

### Fixed

- Fixes a typo in the contributing docs.

## [v3.12.2](https://github.com/lexicalunit/spellbot/releases/tag/v3.12.2) - 2020-07-27

### Changed

- Updates some documentation including screenshots.

## [v3.12.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.12.1) - 2020-07-27

### Added

- Adds the ability to join-up with someone by mentioning them in your lfg/join commands.
- Adds this changelog going back a few releases. It will be used more in future releases.

## [v3.12.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.12.0) - 2020-07-27

### Added

- Adds functional tags for game size. For example, using ~modern will now automatically assume the game size is 2.

## [v3.11.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.11.1) - 2020-07-27

### Changed

- Improves various documentation and usage help.

## [v3.11.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.11.0) - 2020-07-27

### Changed

- Improves a lot of the bot's communication and logging.

## [v3.10.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.10.1) - 2020-07-27

### Added

- Adds documentation for bot permissions.

## [v3.10.0](https://github.com/lexicalunit/spellbot/releases/tag/v3.10.0) - 2020-07-26

### Added

- Adds aliases for a bunch of commands to improve usability.

## [v3.9.3](https://github.com/lexicalunit/spellbot/releases/tag/v3.9.3) - 2020-07-26

### Fixed

- Fixes an issue with event command.

## [v3.9.2](https://github.com/lexicalunit/spellbot/releases/tag/v3.9.2) - 2020-07-26

### Fixed

- Fixes a bug with tag matching that prevented users from being able to correctly join existing games.

## [v3.9.1](https://github.com/lexicalunit/spellbot/releases/tag/v3.9.1) - 2020-07-26

### Fixed

- Fixed an issue so that game embeds will update when users leave the game via the leave command.
