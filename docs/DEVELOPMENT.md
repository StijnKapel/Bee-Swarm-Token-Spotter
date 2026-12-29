# How it works

## Files

| File | Contents |
| --- | --- |
| `token_link.py` | The app: screen capture, models and search loop |
| `tracking.py` | Keeps boxes on moving tokens. Uses nothing from Windows, so it can be tested on its own |
| `window.py` | Looks of the window and the boxes |
| `kinds.py`, `drops.json` | Names, colours and the order of the kinds in the drop model |
| `system_check.py` | System check at startup |
| `benchmark.py`, `benchmark.bat` | Measures the speed of each part and writes `benchmark.txt` |

## Recognition

1. `token_model.onnx` searches the whole screen broadly, reduced to 720 lines. Channels 0-2 are Token Link, channels 3-5 are the light blue coin that Baby Love and all drops share.
2. Every spot is cut out at full sharpness (64x64) and checked. `check_model.onnx` decides whether it is a Token Link, `drop_model.onnx` tells which icon is on the coin.

At startup `best_device()` picks the fastest device. This is needed because Windows sometimes puts a background program on the slow built-in graphics chip.

## Tracking

- `Field` uses optical flow to measure how the field moved (a homography). All boxes move along.
- Searching runs alongside. Its result belongs to an older frame and is moved along first (`since_scan`).
- `weigh` adds up evidence per box. A coin that was recognised often may be edge-on for a moment; a fluke disappears right away.
- If the game has not drawn a new frame, `Field.repeat` skips it. Otherwise the speed seems to be zero and then double, which makes the boxes jitter.
- `pace` takes the speed from the last 60 ms, `Glide` lets the drawn box glide to its position and `LEAD` draws it slightly ahead to make up for display delay.
- Boxes are drawn up to 240 times per second on displays above 90 Hz, and motion is measured up to 120 times per second if the system check allows it. In a simulation with real game footage, drawing more often reduced shaking by about 30%. Measuring motion more than 120 times or searching more than 30 times per second hardly helped.
- `steady` gives every box a fixed size. Coins spin, so the width reported by the model keeps changing.

## How well it works

Measured with a trial version of the models, on parts of a recording it was not trained on. The models in this repository were trained on the whole recording afterwards, and Star Treat was added later:

| | Result |
| --- | --- |
| Real Token Link recognised, per look | 98% |
| Haste mistaken for Token Link, per look | 4% |
| Drop given the right name, per look | 91% |

This is a single recording at 2560x1440. The drops in it were mostly common kinds, such as Treat and Strawberry.

Star Treat was learned from a single icon. Drawn Star Treat coins placed in real game images got the right name in 101 of 120 cases. It has not been tested on a real one.

## Lessons

- `mss` returns BGRA. Really convert it to BGR: a view `[:, :, :3]` makes OpenCV copy the whole screen for every crop.
- Being visible in screen captures and searching at the same time does not work, because the app would see its own boxes.
- The check needs many ordinary counterexamples. With only hard mistakes it got worse.
- Put a PyTorch model back in `eval()` after `torch.onnx.export` before measuring.

## Training data

The training images and scripts are not in this repository. They are crops from the author's own game footage, over 125 MB, and contain artwork from the game.
