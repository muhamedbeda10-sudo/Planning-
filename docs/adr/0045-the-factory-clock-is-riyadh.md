# The factory clock is Riyadh, older moments keep Cairo

The factory is in Saudi Arabia, but the app's factory clock (the day and the time of day of a moment: which shift has begun, what "today" is, the day a Closing was marked Done) was Africa/Cairo. In winter Cairo is an hour behind Riyadh (UTC+2 against UTC+3), so a Night shift that had begun at 19:00 was refused as not started until 20:00, and anything done after Riyadh's midnight counted on the day before (review 11-12, #439).

Beda 12-12 (card): the clock becomes **Asia/Riyadh**; old records keep their day and shift.

- One zone, in `lib/domain/dates.ts` (`FACTORY_ZONE`), which every reading of the clock already went through (#287): `factoryClock`, `factoryDayISO`, `factoryDayStart`, `factoryToday`, the intake's `factoryNow`, `formatDateTime`, the assistant's moment.
- **The change has a moment**, `CLOCK_CHANGE_AT` = 00:00 on Sat 19 Dec 2026, Riyadh (the start of plan week 51). A moment before it still reads on Cairo (`factoryZoneAt`), so a day worked out from an old timestamp (a Closing's Done day on the closed dashboard, Hold since, the Change history's and chats' days) is the day it was. The day of the change is an hour short (22:59 Cairo is followed by 00:00 Riyadh), as a daylight-saving jump would be.
- Recorded rows keep the day and shift typed on them; nothing in the database changes.
- The planner image runs on `TZ=Asia/Riyadh` from its next deploy (it prints dates, it does not read old moments back).
- The assistant is told the zone of the moment it is asked in, and that a timestamp's factory day is read in the zone of its moment.

_Rule test: `lib/domain/dates.test.ts` (ADR 0045: Riyadh from 19 Dec 2026 Riyadh midnight, Cairo before, each day's own midnight), `planner/97_App/tests/test_factory_time.py`._

## Considered Options

- **Switch the zone outright:** every old winter moment between 21:00 and 22:00 UTC would move to the next day (a Closing done at 23:30 Cairo would count a day later). Beda asked that old records keep their day.
- **Store the factory day beside every timestamp:** a migration on several tables for the same result.

## Consequences

- If the release that carries this goes live after 19 Dec 2026, the moments between that day and the deploy were made on Cairo's clock but read on Riyadh's: only winter moments between 21:00 and 22:00 UTC move, a day later. Moving `CLOCK_CHANGE_AT` to the deploy day in the release avoids it; a deploy before it simply keeps Cairo until then.
- An open machine stop that spans the change is timed on the wall clock, so it reads an hour longer (as it already did across Egypt's own daylight-saving jumps).
- In summer Cairo (UTC+3 since Egypt's daylight saving) and Riyadh agree.
