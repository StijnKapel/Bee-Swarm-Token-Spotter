# How it works

## Files

| Folder | Contents |
| --- | --- |
| `app/` | The code of the app |
| `app/models/` | The four AI models |
| `app/data/` | Combos, kinds of drops, and small pictures to recognise bees and digits |
| `app/fonts/` | The Fredoka font |
| `tools/` | `benchmark.bat` measures the speed of each part and writes `benchmark.txt` |
| `docs/` | This page and the pictures in the README |

The code in `app/`:

| File | Contents |
| --- | --- |
| `token_link.py` | The app: screen capture, models and search loop. Start here |
| `tracking.py` | Keeps boxes on moving tokens. Uses nothing from Windows, so it can be tested on its own |
| `window.py` | Looks of the window and the boxes |
| `kinds.py` | Names and colours of everything that gets a box |
| `system_check.py` | System check at startup |
| `hive.py` | The hive combo optimizer: which combos fit, which swaps, what they cost, and reading a hive from a screenshot |
| `hive_page.py` | The Hive page of the window |
| `hive_steps.py` | Shows the swap steps on the hive in the game and sees when one is done |
| `honey.py` | The honey counter: reads the honey bar and works out honey per hour |
| `honey_page.py` | The Honey page of the window |

The app saves `settings.json`, `hive.json` and `honey.json` in `app/`. They are personal and not part of the repository.

## Recognition

1. `token_model.onnx` searches the whole screen broadly, reduced to 720 lines. Channels 0-2 are Token Link, channels 3-5 are the light blue coin that Baby Love and all drops share.
2. Every spot is cut out at full sharpness (64x64) and checked. `check_model.onnx` decides whether it is a Token Link, `drop_model.onnx` tells which icon is on the coin.

Lobs are balls, not coins, so they have a model of their own: `lob_model.onnx` searches the same reduced screen. To check a spot again, the same model looks at a 96x96 crop. Lobs have to score 0.10 higher than the strictness.

At startup `best_device()` picks the fastest device. This is needed because Windows sometimes puts a background program on the slow built-in graphics chip.

## Tracking

- `Field` uses optical flow to measure how the field moved (a homography). All boxes move along.
- Searching runs alongside. Its result belongs to an older frame and is moved along first (`since_scan`).
- `weigh` adds up evidence per box. A coin that was recognised often may be edge-on for a moment; a fluke disappears right away.
- If the game has not drawn a new frame, `Field.repeat` skips it. Otherwise the speed seems to be zero and then double, which makes the boxes jitter.
- `pace` takes the speed from the last 60 ms, `Glide` lets the drawn box glide to its position and `LEAD` draws it slightly ahead to make up for display delay.
- Boxes are drawn up to 240 times per second on displays above 90 Hz, and motion is measured up to 120 times per second if the system check allows it. In a simulation with real game footage, drawing more often reduced shaking by about 30%. Measuring motion more than 120 times or searching more than 30 times per second hardly helped.
- Lobs fly by themselves. `own` is the speed that is left after the motion of the field; it is corrected at every search (`fly`).
- `steady` gives every box a fixed size. Coins spin, so the width reported by the model keeps changing.

## Hive combos

- `places` lists every spot where a combo fits in a hive of 5 columns and 10 rows. `solve` keeps filling the hive in a random order for 1.5 seconds and keeps the best result: as many combos as possible, then as many bees as possible that can stay where they are.
- `arrange` turns that into swaps. Bees outside the combos only move to make room.
- `find` looks for the hive on a screenshot: `shapes` searches for six-sided outlines at many sizes, `connect` links the ones that are neighbours, and `fit` lays a grid over them, also when the hive is seen at an angle. `count` then checks every cell for a level number and a face, and picks the part of the grid that is the hive. Slots fill row by row, so the last bee gives the count.
- If that fails, the player clicks the four corners and `count_between` tries every number of rows.
- `read` names the bees: `Eyes` compares each cell with `bee_looks.json` and with bees the player corrected earlier.
- `gifted`: the wall inside the cell of a gifted bee is pure yellow (no blue at all), in a normal cell it is dark gold, and yellow faces do contain some blue. On 5 screenshots of one hive this was right for 120 of 120 cells, except for two bees that the player had marked as gifted and that show no yellow anywhere.
- `Follow` in `hive_steps.py` finds the hive with the same functions, compares the names with the hive in the app to know which rows are in view (`place`), and then only checks a few times per second whether the pictures of the two cells have changed places. In real screenshots with swapped cells it noticed 112 of 116 swaps and never one that did not happen.
- The player's hive is saved in `hive.json`, which is not part of the repository.

## Honey counter

- `locate` searches the top quarter of the screen for the word "Honey", at several sizes. After that only the bar itself is captured, once per second.
- `number` cuts out the yellow digits and compares them with drawn digits (`honey_looks.json`). The commas have to be in the right places, otherwise the reading is thrown away.
- `Meter` counts a reading only when the next one agrees with it. A lower number is counted as honey spent. Gaps longer than 5 minutes stop the clock.
- Tested on 89 screenshots and 1,250 frames from recordings at 2560x1440: all were read and the number never went back within a recording. Other sizes, from 70% to 300%, were tested by scaling those screenshots. Numbers above about 100 billion were only tested on drawn bars; there a reading is sometimes skipped.

## How well it works

Measured with a trial version of the models, on parts of a recording it was not trained on. The models in this repository were trained on the whole recording afterwards, and Star Treat was added later:

| | Result |
| --- | --- |
| Real Token Link recognised, per look | 98% |
| Haste mistaken for Token Link, per look | 4% |
| Drop given the right name, per look | 91% |

This is a single recording at 2560x1440. The drops in it were mostly common kinds, such as Treat and Strawberry.

Lobs were learned from drawn balls and 259 real ones. In two recordings (60 seconds) that were kept out of training, 14 of the 20 boxes were on a real lob; the other 6 were short, and 92% of the time a box was visible it was right. How many lobs were missed was not counted. In a simulation at 120 frames per second the box was on the lob 97% of the time, about 3 pixels off. With only 5 searches per second (a slow PC) lobs are too fast to follow.

Star Treat was learned from a single icon. Drawn Star Treat coins placed in real game images got the right name in 101 of 120 cases. It has not been tested on a real one.

## Lessons

- `mss` returns BGRA. Really convert it to BGR: a view `[:, :, :3]` makes OpenCV copy the whole screen for every crop.
- Being visible in screen captures and searching at the same time does not work, because the app would see its own boxes.
- The check needs many ordinary counterexamples. With only hard mistakes it got worse.
- Put a PyTorch model back in `eval()` after `torch.onnx.export` before measuring.

## Training data

The training images and scripts are not in this repository. They are crops from the author's own game footage, over 125 MB, and contain artwork from the game.
