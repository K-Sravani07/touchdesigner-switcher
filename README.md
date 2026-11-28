# Switcher

A hand-controlled point-cloud effect built in TouchDesigner. Two 3D tree models are shown as clouds of
250,000 colored dots in front of your webcam picture. The trees follow your hand, scatter into particles when you
open your palm, and swap when you make a fist.

## Controls

|Gesture|What happens|
|-|-|
|Open palm|The tree breaks into scattered particles|
|Closed fist|Swaps to the other tree (smooth morph)|
|Hand moves|The tree follows your hand|
|No hand in view|The tree shrinks away, and grows back at your hand when it returns|

## Requirements

* Windows, TouchDesigner 2025.32280 (built and tested on this build)
* A webcam (the MediaPipe plugin limits input to 720p)
* Blender 5.x, only to convert your own 3D models to point clouds

## Setup

This repository leaves out the 3D models and the MediaPipe plugin (size and licensing), so you need to add them:

1. **MediaPipe plugin:** download `release.zip` from the Releases page of
https://github.com/torinmb/mediapipe-touchdesigner (not the "Source code" zip). Unzip it into this folder so you
have `MediaPipe/toxes/MediaPipe.tox` and `MediaPipe/toxes/hand\_tracking.tox`.
2. **Models:** put two `.glb` models in a `Geo` folder (this project uses two tree models, named `fantasy` and `weeping`).
3. **Convert them:** open `tools/convert\_trees.py` in Blender (Scripting tab), edit `PROJECT\_DIR` and `MODELS`, and run it.
It writes `Geo/fantasy.ply` and `Geo/weeping.ply`, each about 3.6 MB.
4. Open the newest `Switcher.#.toe` in TouchDesigner and choose your webcam in the `MediaPipe` node.

## How it works (short version)

* Each model becomes 250,000 colored points. Positions and colors are stored as two 500 x 500 images.
* Two Switch TOPs blend between the models. A Noise TOP adds the scatter.
* One point sprite is copied 250,000 times (instancing) using those images as positions and colors.
* The MediaPipe plugin supplies hand data: `Open\_Palm` and `Closed\_Fist` gestures drive the scatter and the swap.
Hand position drives the placement.
* A Hold CHOP keeps the last position while the hand is missing, so the tree appears at your hand without sliding in.

## Credits

* MediaPipe TouchDesigner plugin: Torin Blankensmith, https://github.com/torinmb/mediapipe-touchdesigner
* 3D models (Sketchfab), both licensed under [CC Attribution (CC BY)](https://creativecommons.org/licenses/by/4.0/):

  * "Stylized Low Poly Fantasy Tree" by Varvara, [https://sketchfab.com/3d-models/stylized-low-poly-fantasy-tree-7e79cd8f8a794481b0924cda2db50204](https://sketchfab.com/3d-models/stylized-low-poly-fantasy-tree-7e79cd8f8a794481b0924cda2db50204)
  * "Weeping Cherry Blossom Tree (Sakura)" by FreeHive8006, [https://sketchfab.com/3d-models/arbol-de-cerezo-lloron-3d-o-weeping-41d9f06f1a65476fb31d5b885d078563](https://sketchfab.com/3d-models/arbol-de-cerezo-lloron-3d-o-weeping-41d9f06f1a65476fb31d5b885d078563)
* Changes made: the models were converted to colored point clouds (250,000 points each) and displayed as particles.

