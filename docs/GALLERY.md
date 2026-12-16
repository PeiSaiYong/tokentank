# Gallery

Every look, state and size of the Token Tank widget, in light and dark mode.
All pictures show the same sample numbers at the same moment.

Choose a look with the two lines under `YOUR LOOK` at the top of `widget/widget.js`:

```js
const PIXEL = true;    // true: pixel Tanks. false: plain icons (a bell, a lightning bolt, a tick).
const COLOUR = true;   // true: brand colours. false: black and white only.
```

## Every state

Each row shows the medium widget with all four AIs in one state, in each of the four looks.

- **Needs you:** a session is waiting for your answer, so the tile turns into a dark band.
- **Working:** a session is running, or the AI's usage went up in the last 10 minutes.
- **Done:** a session finished in the last 10 minutes.
- **Resting:** nothing is going on, so the tile shows when the weekly limit resets.

<img src="images/gallery/states.png" alt="The medium widget in each state (Needs you, Working, Done, Resting) and each look" width="100%">

## Tank's faces

Each AI has its own Tank in its colours, and its face shows that AI's state.

<img src="images/tank-poses.png" alt="One Tank per AI, and Tank's four faces" width="60%">

## Every look and size

Small, medium and large, with a mix of states: Claude has a session waiting for your answer and one that just finished, ChatGPT has two sessions working, and Antigravity and Grok are resting.

### Pixel Tanks, colour (the default)

<p>
<img src="images/gallery/pixel-colour-light.png" alt="Pixel Tanks in colour, light mode" width="49%">
<img src="images/gallery/pixel-colour-dark.png" alt="Pixel Tanks in colour, dark mode" width="49%">
</p>

### Plain icons, colour

<p>
<img src="images/gallery/icons-colour-light.png" alt="Plain icons in colour, light mode" width="49%">
<img src="images/gallery/icons-colour-dark.png" alt="Plain icons in colour, dark mode" width="49%">
</p>

### Pixel Tanks, black and white

<p>
<img src="images/gallery/pixel-bw-light.png" alt="Pixel Tanks in black and white, light mode" width="49%">
<img src="images/gallery/pixel-bw-dark.png" alt="Pixel Tanks in black and white, dark mode" width="49%">
</p>

### Plain icons, black and white

<p>
<img src="images/gallery/icons-bw-light.png" alt="Plain icons in black and white, light mode" width="49%">
<img src="images/gallery/icons-bw-dark.png" alt="Plain icons in black and white, dark mode" width="49%">
</p>

## The live page

Every limit of every plan, with a countdown to each reset.

<p>
<img src="images/live-page-light.png" alt="The live web page" width="32%">
<img src="images/live-page-dark.png" alt="The live web page in dark mode" width="32%">
</p>
