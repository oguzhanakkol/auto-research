// Pixel art characters, 16 x 18. An agent's YAML picks one with `character:` and `color:`.
// To add one, draw the rows that differ from the body. "." is empty, "e" is an eye,
// "c" and "d" are the agent's color and its shade; the other letters are in `palette`.

const palette = {
  s: "#e8b48c", h: "#5b3a29", m: "#a65a4a", e: "#1a1d33", k: "#2b3052", K: "#3d4470", w: "#f4f1e6", W: "#b4bdd6",
  g: "#ffd35c", y: "#b98a35", b: "#8a5a3b", r: "#d9483b", u: "#8fe3f5", o: "#c8682f", n: "#2f6b57",
};

const body = { 4: [
  ".....hhhhhh.....", "....hhhhhhhh....", "....hssssssh....", "....sesssses....", "....ssssssss....", ".....ssmmss.....",
  "...cccccccccc...", "..cccccccccccc..", "..cdccccccccdc..", "..sdccccccccds..", "....cccccccc....", "....kkkkkkkk....",
  "....kkk..kkk....", "....kkk..kkk....",
] };
const desk = { 11: ["....WWWWWWWW....", "....WWWuuWWW....", "....WWWWWWWW....", ".bbbbbbbbbbbbbb.", ".yyyyyyyyyyyyyy.", ".bb..........bb.", ".bb..........bb."] };
const letter = { 0: ["wwwwwwwww", "wcwwwwwcw", "wwcwwwcww", "wwwcwcwww", "wwwwcwwww", "wwwwwwwww"] };

// look: rows drawn over the body. prop: what the character holds, moving while it works.
const characters = {
  king: {
    look: { 1: ["....g..gg..g....", "....gg.gg.gg....", "....gggggggg....", "....grggggrg....", "....wwwwwwww...."],
      8: ["....wwwwwwww....", "....wwwmmwww....", "...ccwwwwwwcc...", "..ccccwwwwcccc.."], 14: ["....gggggggg....", "....cccccccc...."] },
    prop: { 6: ["..............g.", ".............ggg", "..............g.", "..............y.", "..............y.", "..............y.", "..............y.", "..............y."] },
  },
  explorer: {
    look: { 2: [".....bbbbbb.....", ".....bbbbbb.....", ".....yyyyyy.....", "..bbbbbbbbbbbb.."], 10: ["...ccbccccbcc...", "..cccbccccbccc..", "..cdcbccccbcdc.."], 14: ["....yyygyyyy...."] },
    prop: { 7: ["...........yyggu", "...........yyggu"] },
  },
  gentleman: {
    look: { 0: [".....KKKKKK.....", ".....KKKKKK.....", ".....KKKKKK.....", ".....rrrrrr.....", "...KKKKKKKKKK..."],
      6: ["....hsssgggh....", "....sessgseg....", "....sssssggg....", ".....hhhhhh.....", "...cccrwwrccc...", "..ccccwwwwcccc..", "..cdcccwwcccdc.."] },
    prop: { 10: ["............wwww", "............wKKw", "............wwww", "............wKKw", "............wwww"] },
  },
  scholar: {
    look: { 1: [".....KKKKKK.....", "..KKKKKKKKKKKK..", ".....KKKKKK..g..", "....KKKKKKKK.g..", "....hhhhhhhh.g.."],
      10: ["...ccggggggcc...", "..cccggwwggccc.."], 15: ["....cccccccc....", "....cccccccc...."] },
    prop: { 9: ["...........bbbbb", "...........bnnnb", "...........bnwnb", "...........bnnnb", "...........bbbbb"] },
  },
  scientist: {
    look: { 2: ["...w.wwwwww.w...", "..wwwwwwwwwwww..", "..wwwwwwwwwwww..", "...wwwwwwwwww...", "...wwssssssww...", "....ueukkueu...."],
      10: ["...wwwccccwww...", "..wwwwwccwwwww..", "..wWwwwccwwwWw..", "..sWwwwwwwwwWs..", "....wwwwwwww....", "....wwwwwwww...."] },
    prop: { 8: [".............ww.", ".............uu.", ".............uu.", "............uccu", "............cccc", "............cccc"] },
  },
  detective: {
    look: { 2: ["......cccc......", "....cccccccc....", "....cdcdcdcd....", "..cccccccccccc..", "....cssssssc...."], 9: [".....ssmbbbb....", "...cdcdcdcdcd...", "..cdcdcdcdcdcd.."] },
    prop: { 5: [".............gg.", "............guug", "............guug", ".............gg.", ".............y..", ".............y..", ".............y.."] },
  },
  monk: {
    look: { 3: [".....cccccc.....", "....cccccccc....", "...cccccccccc...", "...ccsssssscc...", "...csessssesc...", "...ccsssssscc...", "....ccsmmscc...."],
      14: ["....yyyyyyyy....", "....cccccccc....", "....cccccccc...."] },
    prop: { 4: ["..............w.", ".............ww.", ".............ww.", ".............wW.", ".............w..", "............w...", "............k..."] },
  },
  geometer: {
    look: { 3: [".....oooooo.....", "....oooooooo....", "....ooooosso....", "....osssssso....", "....sesssses....", "....ssssssss....", "....soooooos....",
      "...ccwwkkwwcc...", "..ccccwwwwcccc..", "..cdccwggwccdc.."] },
    prop: { 6: [".............g..", ".............W..", "............WWW.", "............W.W.", "...........W...W", "...........W...W", "...........W...r"] },
  },
  robot: {
    look: { 1: [".......gg.......", ".......WW.......", "....WWWWWWWW....", "....WWWWWWWW....", "....WWWWWWWW....", "....WuuuuuuW....", "....WeuuuueW....", "....WWWWWWWW....", ".....WWWWWW....."] },
    prop: {},
  },
};

/** SVG rectangles for some rows of pixels, one per run of equal colors. */
function pixels(layer, keep = () => true) {
  return Object.entries(layer).flatMap(([first, rows]) => rows.flatMap((row, i) => {
    const y = +first + i;
    return [...row.matchAll(/([^.])\1*/g)].filter(([, color]) => keep(color, y)).map(({ 0: run, 1: color, index }) =>
      `<rect x="${index}" y="${y}" width="${run.length}" height="1" class="px-${color}"/>`);
  })).join("");
}

export function drawCharacter({ character, color }) {
  const { look, prop } = characters[character] ?? characters.robot;
  const rows = [];
  for (const layer of [body, look])
    for (const [first, lines] of Object.entries(layer)) lines.forEach((line, i) => rows[+first + i] = line);
  const figure = Object.fromEntries(Object.entries(rows).map(([y, row]) => [y, [row]]));
  const isEye = c => c === "e";
  return `<svg class="character" viewBox="0 -1 16 19" style="--color:${color}" aria-hidden="true">
    <g class="lower">${pixels(figure, (c, y) => y >= 10)}</g>
    <g class="upper">${pixels(figure, (c, y) => y < 10 && !isEye(c))}
      <g class="lids">${pixels(figure, (c, y) => isEye(c))}</g><g class="eyes">${pixels(figure, isEye)}</g></g>
    <g class="desk">${pixels(desk)}</g>
    <g class="prop">${pixels(prop)}</g>
  </svg>`;
}

export const drawLetter = color => `<svg viewBox="0 0 9 6" style="--color:${color}">${pixels(letter)}</svg>`;

document.head.insertAdjacentHTML("beforeend", `<style>
  svg:has(> * rect, > rect) { shape-rendering: crispEdges; }
  ${Object.entries(palette).map(([key, value]) => `.px-${key} { fill: ${value}; }`).join(" ")}
  .px-c { fill: var(--color); } .px-d { fill: color-mix(in srgb, var(--color) 70%, #0b1022); }
</style>`);
