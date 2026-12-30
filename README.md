# Bee Swarm Token Spotter

A Windows app that draws boxes around Token Links, Baby Love, lobs and drops in **Bee Swarm Simulator** (Roblox), so you spot them faster. It also has a **hive combo optimizer** that shows which combos fit in your hive together, and a **honey counter** that shows how much honey you make per hour. Recognition is done by small AI models that run on your own PC.

![The app window](docs/window.png)

The app only looks at your screen. It never clicks or moves anything, and it does not send any data.

> **Made completely by AI.** [Claude](https://claude.ai), the AI model from Anthropic, wrote all the code and documentation, trained the recognition models and drew the icons in the app. The owner of this repository came up with the idea, supplied the game footage and tested the app while playing.

## Install

**The easy way.** Download [`Bee_Swarm_Token_Spotter.exe`](Bee_Swarm_Token_Spotter.exe) (click **Download raw file** on its page) and double-click it. The first start takes a little longer, because the app unpacks itself. You do not need Python or administrator rights.

Windows may say it does not recognise the app, because it is not signed by a company. Click **More info** and then **Run anyway** if you trust it.

To remove the app, delete the exe and the folder `%LOCALAPPDATA%\Bee Swarm Token Spotter`.

**With Python (3.10 or newer).** Download this code and double-click `start_token_link.bat`. It installs the required packages and starts the app. You can also do it yourself:

```
py -m pip install -r requirements.txt
py app\token_link.py
```

You need Windows 10 or 11 (64-bit). A separate graphics card helps, but is not required.

## Use

1. Put Roblox in full screen on your main display.
2. Start the app. It first takes a few seconds to measure how fast your PC is and adjusts itself to that.
3. Click the big **Start** coin.

Click the small coins to choose what gets a box. Looking for **Lobs** costs extra computing time, so switch that one off first if your PC is slow. Drag **Strictness** to the left to find more, or to the right for fewer wrong boxes.

The boxes also show up on screenshots you take with Windows + Shift + S.

## Hive combos

Click **Hive** at the top of the window.

![The hive page](docs/hive.png)

1. In the game, stand in front of your hive and click **View Hive**, so the whole hive is in view.
2. In the app, click **Read from screen**. It finds the hive, counts the bees, names them and sees which ones are gifted. Click a bee if its star is wrong, and use − and + if the count is wrong. You can also fill in the hive yourself: set the slots, click a cell to change the bee, right-click it to make it gifted.
3. Pick a goal, such as Pollen or Bombs & lobs, and click **Optimize**.
4. **Plan** shows the combos that fit together, **Swaps** the steps to get there and **Slot Swappers** what that costs.
5. Under **Swaps**, click **Show on my hive**. With View Hive open in the game, the app outlines the two bees to swap and draws an arrow between them. When you have swapped them, it sees that, changes the hive in the app and goes to the next step. Click **Done, next step** if it does not notice.

Under **All combos** you can search for one combo, see which bees you are missing and make a plan for just that one.

The app knows 151 combos, not all of them. Reading a hive from the screen works for bees the app has seen before; it remembers the ones you correct. It can only count bees it can see, and a hive with fewer than 7 bees may not be found. A gifted star is missed when a combo outline covers the yellow edge inside the cell.

## Honey per hour

Click **Honey** at the top of the window.

![The honey page](docs/honey.png)

The app reads the honey bar at the top of the game once per second and starts counting by itself. Put Roblox in full screen on your main display, so it can see the bar.

- **Honey per hour** is the average of the last hour, or since the start if that is shorter. Honey you spend does not lower it.
- **Goal:** type how much honey you want, such as `50B`, to see how long it still takes at this speed.
- **Start over** sets everything back to zero. Closing the app does that too; only your goal is saved.

If the bar is out of sight for more than 5 minutes, that time does not count.

## What it recognises

- Tokens: Token Link and Baby Love.
- Lobs: the balls that some combos throw. They all get the name "Lob", whatever is in them.
- Drops: Star Treat, Star Jelly, Glue, Gumdrops, Diamond Egg, Slot Swapper, Enzymes, Oil, Glitter, Red Extract, Blue Extract and Stinger.
- About forty other drops, such as Treat, Royal Jelly and Ticket.

The app makes mistakes. A white seed or a gumdrop sometimes gets a lob box. Haste looks like Token Link when seen at an angle, and most rare drops were learned from drawn coins and have hardly been tested on real ones.

## Read more

[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) explains how recognition and tracking work.

## License

The code is available under the [MIT License](LICENSE). The Fredoka font is covered by the SIL Open Font License, see [Fredoka-LICENSE.txt](app/fonts/Fredoka-LICENSE.txt).

This is a player's project. It is not affiliated with Roblox or the maker of Bee Swarm Simulator.
