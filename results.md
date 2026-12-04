# Benchmark results

MemoryMesh vs a naive append-only memory ("keep everything, the newest message wins"),
on **72 conflict scenarios** (72 checks). Both memories get exactly the
same parsed facts; only the memory logic differs. MemoryMesh ran with its built-in
rules only (no AI, no internet).

| | Scenarios passed | Accuracy |
|---|---:|---:|
| **MemoryMesh** | 66 / 72 | **92%** |
| Naive append-only memory | 25 / 72 | 35% |

## By category

| Category | Scenarios | MemoryMesh | Naive memory |
|---|---:|---:|---:|
| Updates: a newer fact replaces an older one | 8 | 8 (100%) | 8 (100%) |
| More detail: a fact gets refined | 6 | 6 (100%) | 4 (67%) |
| Both true: different contexts or several values | 10 | 10 (100%) | 0 (0%) |
| Rumours: a weaker source contradicts a trusted one | 8 | 8 (100%) | 0 (0%) |
| Repeats: the same fact told twice | 6 | 6 (100%) | 6 (100%) |
| Old news: an older fact arrives later | 8 | 8 (100%) | 0 (0%) |
| Context: answering for work, home, weekends… | 6 | 6 (100%) | 1 (17%) |
| Time: what was true on a past day | 6 | 6 (100%) | 1 (17%) |
| Knock-on effects: facts that rely on other facts | 8 | 8 (100%) | 4 (50%) |
| Hard cases: known limits (pronouns, wording it doesn't know yet) | 6 | 0 (0%) | 1 (17%) |

## Where MemoryMesh got it wrong

| Scenario | Story | Question | Correct answer | It said |
|---|---|---|---|---|
| hard-01 | Pronoun: 'she' (not understood: “She moved to Mumbai in 2025”) | Now: Asha · lives in | Mumbai | Goa |
| hard-02 | Pronoun: 'he' (not understood: “He joined Microsoft in 2024”) | Now: Vikram · works at | Microsoft | Google |
| hard-03 | More RAM is an upgrade, not a second thing | Now: Server A · owns | 32 GB RAM | 16 GB RAM + 32 GB RAM |
| hard-04 | Stopped liking something | Now: Richal · likes | nothing | tea |
| hard-05 | Time of day as context | Now: Richal · drinks | coffee in the morning + tea in the evening | tea in the evening |
| hard-06 | Birthday said another way (not understood: “I turned 31 last week”) | Now: Richal · age | 31 | 30 |

## Where the naive memory got it wrong

| Scenario | Story | Question | Correct answer | It said |
|---|---|---|---|---|
| modify-05 | Vaguer fact arrives later | Now: Richal · works at | Infosys as a data analyst | Infosys |
| modify-06 | Vaguer location arrives later | Now: Meera · lives in | Pune near Baner | Pune |
| coexist-01 | Tea at home, coffee at work | Now: Richal · drinks | coffee + tea | coffee |
| coexist-02 | Juice at home, water at work | Now: Asha · drinks | juice + water | water |
| coexist-03 | Weekday job, weekend job | Now: Vikram · works at | Google + a cafe | a cafe |
| coexist-04 | Two homes | Now: Meera · lives in | Goa + Pune | Goa |
| coexist-05 | Language at work and at home | Now: Richal · speaks | English + Marathi | Marathi |
| coexist-06 | Office drink, home drink | Now: Ravi · drinks | green tea + milk | milk |
| coexist-07 | Two hobbies | Now: Richal · likes | chess + cricket | chess |
| coexist-08 | Two interests | Now: Asha · likes | music + painting | music |
| coexist-09 | Two languages | Now: Vikram · speaks | Hindi + Tamil | Tamil |
| coexist-10 | Two allergies | Now: Meera · allergic to | dust + peanuts | dust |
| reject-01 | Rumour about my city | Now: Richal · lives in | Pune | Mumbai |
| reject-02 | Colleague gets my job wrong | Now: Richal · works at | TCS | Wipro |
| reject-03 | Guess contradicts my diet | Now: Richal · diet | vegetarian | eats meat |
| reject-04 | Old web page about a server | Now: Server A · runs | Python 3.12 | Python 3.8 |
| reject-05 | Rumour about a friend | Now: Asha · lives in | Goa | Delhi |
| reject-06 | Guess about my drink | Now: Richal · drinks | tea | coffee |
| reject-07 | Website gets a job wrong | Now: Vikram · works at | Google | Amazon |
| reject-08 | Rumour about my age | Now: Richal · age | 30 | 45 |
| old-news-01 | Old address arrives late | Now: Richal · lives in | Pune | Mumbai |
| old-news-02 | Old job arrives late | Now: Richal · works at | TCS | Infosys |
| old-news-03 | Old Python version arrives late | Now: Server A · runs | Python 3.12 | Python 3.9 |
| old-news-04 | Friend's old city arrives late | Now: Asha · lives in | Goa | Chennai |
| old-news-05 | Friend's old job arrives late | Now: Vikram · works at | Microsoft | Google |
| old-news-06 | Old city from an old diary | Now: Meera · lives in | Pune | Delhi |
| old-news-07 | Old OS arrives late | Now: Server B · runs | Ubuntu 24.04 | Ubuntu 20.04 |
| old-news-08 | Childhood city arrives late | Now: Richal · lives in | Delhi | Kolkata |
| context-01 | What do I drink at work? | Now: Richal · drinks (work) | coffee | tea |
| context-02 | What do I drink at home? | Now: Richal · drinks (home) | tea | coffee |
| context-03 | Where does Vikram work on weekends? | Now: Vikram · works at (weekends) | a cafe | Google |
| context-05 | General fact answers for home | Now: Richal · drinks (home) | water | coffee |
| context-06 | What does Ravi drink at work? | Now: Ravi · drinks (work) | green tea | milk |
| time-01 | Where did I live in mid-2025? | On 2025-06-01: Richal · lives in | Delhi | Pune |
| time-02 | Where did I work in 2023? | On 2023-01-01: Richal · works at | Infosys | TCS |
| time-03 | Which Python ran in mid-2024? | On 2024-06-01: Server A · runs | Python 3.11 | Python 3.12 |
| time-05 | Before anything was known | On 2019-06-01: Richal · lives in | nothing | Pune |
| time-06 | Where did Meera live in 2020? | On 2020-05-05: Meera · lives in | Delhi | Pune |
| dep-01 | Library breaks after a server upgrade | Needs review? Library X · requires | yes | no |
| dep-03 | Already broken when added | Needs review? Library Y · requires | yes | no |
| dep-04 | Gym pass after moving cities | Needs review? Richal's gym pass · requires | yes | no |
| dep-05 | Commute depends on where I live | Needs review? Richal's commute · depends on | yes | no |
| hard-01 | Pronoun: 'she' (not understood: “She moved to Mumbai in 2025”) | Now: Asha · lives in | Mumbai | Goa |
| hard-02 | Pronoun: 'he' (not understood: “He joined Microsoft in 2024”) | Now: Vikram · works at | Microsoft | Google |
| hard-04 | Stopped liking something | Now: Richal · likes | nothing | tea |
| hard-05 | Time of day as context | Now: Richal · drinks | coffee in the morning + tea in the evening | tea in the evening |
| hard-06 | Birthday said another way (not understood: “I turned 31 last week”) | Now: Richal · age | 31 | 30 |

## How to reproduce

```powershell
.\.venv\Scripts\python.exe -m memorymesh.benchmark
```

The stories are in `memorymesh/scenarios.py`; the naive memory is `memorymesh/naive.py`. This run took 130 ms. `tests/test_benchmark.py` re-runs the benchmark and fails if these numbers are out of date.
