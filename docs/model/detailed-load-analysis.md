# Detailed load analysis

Detailed appliance analysis is optional. Quick mode remains the shortest path
and uses its own monthly-consumption draft.

The appliance inventory distinguishes:

1. connected installed running power;
2. maximum simultaneous running power;
3. starting/surge power;
4. normal monthly operating energy;
5. future planned load;
6. explicitly selected critical backup load.

Rows can be added, edited, or removed on My Decision. Each row stores quantity,
running and starting watts, schedule, active months, day/evening/overnight
fractions, simultaneous quantity and group, current/future/backup selection,
future start year, priority, and notes.

The normalised profile is built once before candidate search and reused by
solar sizing, the monthly energy and bill ledgers, dispatch, inverter screening,
backup, uncertainty, reports, and saved plans.

Connected load is informational. It is not annual energy, simultaneous load,
battery capacity, or backup load. Only explicitly backup-selected rows enter
critical continuous and surge calculations.

Future load remains outside the current bill baseline. The result separately
shows current-use sizing and a future-ready screen.
