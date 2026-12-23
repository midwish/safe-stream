# Safe Stream

A streaming data pipeline that protects the people in the data. Events from a video app arrive nonstop, get cleaned, wait in a queue, and are stored exactly once, even when parts of the system crash. Anyone in the data can see what is stored about them, pause sharing, or delete all of it.

![Status page](docs/status.png)

## Does it hold up?

`crash_test.py` streams real events while it kills workers mid-batch, kills the web server, sends events twice, breaks some, and loses replies. Then it counts the original file with separate code and compares every hourly total.

| Full run | |
| --- | --- |
| Real events | 2,622,668 |
| Events received, with duplicates and broken ones | 2,711,442 |
| Workers killed | 180 |
| Web server killed | 35 |
| Duplicates ignored | 80,747 |
| Events lost or counted twice | **0** |
| Speed on a 2-core machine | about 15,000 events a second |

## How it works

```
sender.py  ->  collector.py  ->  queue  ->  worker.py (2 or more)  ->  views and hourly totals
(the app)      cleans events                checks and stores          report.py, app.py, web/
```

**Reliable**
- The sender retries with longer and longer waits until the collector says an event is on disk.
- A worker borrows a batch for 20 seconds. If it dies, the batch goes to another worker.
- Storing events, updating totals and clearing the queue happen in one transaction, so it is all or nothing.
- Every event has a unique ID, so sending it twice changes nothing.
- An event that breaks a rule is set aside with the reason. After the cause is fixed, one click sends it through again.
- An event that keeps failing is handled alone, so it cannot hold up 499 good ones.

**Private**
- Real IDs are swapped for codes before anything is written to disk. The codes use a secret key, because a plain hash of a guessable ID is easy to reverse.
- Fields nobody asked for, such as an email address, are thrown away at the door.
- Deleting a person removes their events, waiting events and set-aside events, and corrects the totals. The old rows are overwritten on disk, not just hidden. Only the code is kept, so that events arriving later can be turned away.
- The buyer report hides groups under 20 people. If only one group in a row is hidden, a second one is hidden too, because otherwise you could work out the first by subtracting.

## Run it

Needs Python 3.12 or newer. The dashboard is already built, so you do not need Node to use it.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python run.py
```

Open http://127.0.0.1:5054. On **Your data**, try `m20` or any ID from `data/members.csv`.

| Command | What it does |
| --- | --- |
| `python -m pytest` | 32 tests of the pipeline, privacy and API |
| `python crash_test.py` | The crash test on the sample data, about 10 seconds |
| `python crash_test.py --no-kills` | Speed without crashes |

To change the dashboard (React, TypeScript, Vite), run `npm install` in `web/`, then `npm run dev` while `run.py` is running. `npm test` runs its 6 tests and `npm run build` rebuilds it.

**Try this:** screen 11 is missing from `rules.json`, as if the app had just launched a new screen. Its events are set aside. Add 11 to `known_screens`, open **Set aside** and send them again.

## Choices and limits

- **The queue is a database table, not Kafka.** That makes one transaction possible across the queue and the storage. With Kafka and a separate warehouse, an event could be delivered twice after a crash, and the unique event ID is what would keep the totals right.
- **SQLite allows one writer at a time.** Past a few workers, extra ones do not help. PostgreSQL would be the next step.
- **The report is not perfectly private.** Someone who compares it before and after a deletion could learn something small. Differential privacy, which adds random noise, is the stronger fix.
- **There is no login.** It only accepts connections from your own computer.
- **Backups are not covered.** A real system would also have to delete people from those.

## Data

Views come from [KuaiRand-Pure](https://kuairand.com) (Gao et al., 2022), a public dataset from the Kuaishou video app with anonymous users, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). `data/` holds 93,112 events from 1,000 randomly chosen people, with columns renamed and event IDs added, under the same license. The sharing choices, the buyer and the sending problems are made up for this project. `make_data.py` builds a larger file from the full dataset.
