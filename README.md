# The Elf Calculator solver

An offline arithmetic-program solver for the Kaggle Santa 2026 challenge. Each instruction uses two existing positive integers and stores one result in a register. All targets in a puzzle must have appeared before the program finishes. The score is the sum of instruction counts over the 1,000 official puzzles. [Competition data and rules](https://www.kaggle.com/competitions/santa-2026/data)

## Run

Attach the competition dataset to [submission.ipynb](submission.ipynb), disable Internet and run all cells. The notebook writes `submission.csv` in the working directory with `id,program` columns. It checks every scored ID, every instruction and every target before writing.

For Python 3.9 or newer, point the command at an authorized local dataset folder.

```text
python 求解器.py /path/to/santa-2026
```

The solver tries multiple radix chains with shared register values and chooses the shortest verified candidate for each puzzle. It can also prune the supplied `sample_submission.csv` and compare against that program. Each standalone result is verified with a separate interpreter. Search is heuristic.

## Local results

| Input | Valid programs | Total instructions |
| --- | ---: | ---: |
| Official worked example | 1 | 4 |
| Deterministic synthetic stress set | 1,000 | 233,343 |
| Official scored set | Pending authorized download | — |

Final deadline 2027-01-28 23:59 UTC, or 2027-01-29 07:59 Beijing. Code under [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0).
