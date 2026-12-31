function spool(color, i) {
  const wire = Array.from(
    { length: 27 },
    (_, j) =>
      '<path d="M' +
      (45 + j * 2.6) +
      ' 17a27 46 0 0 1 0 92" stroke="#000" stroke-opacity=".20" fill="none" stroke-width="1"/>',
  ).join("");
  return `<svg viewBox="0 0 192 130" aria-hidden="true"><defs>
<linearGradient id="r${i}" x2="0" y2="1"><stop stop-color="#758087"/><stop offset=".25" stop-color="#445158"/><stop offset="1" stop-color="#212b30"/></linearGradient>
<linearGradient id="g${i}" x2="0" y2="1"><stop stop-color="#000" stop-opacity=".1"/><stop offset=".23" stop-color="#fff" stop-opacity=".36"/><stop offset=".4" stop-color="#fff" stop-opacity="0"/><stop offset=".7" stop-color="#000" stop-opacity=".09"/><stop offset="1" stop-color="#000" stop-opacity=".56"/></linearGradient>
</defs><ellipse cx="99" cy="118" rx="72" ry="7" fill="#101619" opacity=".75"/>
<g transform="rotate(-7 96 65)">
<ellipse cx="51" cy="63" rx="32" ry="55" fill="url(#r${i})" stroke="#617079"/>
<path id="s${i}" d="M50 17h79v92H50a27 46 0 0 1 0-92" fill="${color}"/>
<use href="#s${i}" fill="url(#g${i})" style="mix-blend-mode:multiply"/>
<path d="M50 17h79v92H50a27 46 0 0 1 0-92" fill="url(#g${i})"/>${wire}
<ellipse cx="131" cy="63" rx="33" ry="55" fill="url(#r${i})" stroke="#637179"/>
<ellipse cx="136" cy="63" rx="33" ry="55" fill="#2d383f" stroke="#7a878f"/>
<ellipse cx="136" cy="63" rx="27" ry="46" fill="#1b2429" stroke="#13191c"/>
<ellipse cx="136" cy="63" rx="22" ry="38" stroke="${color}" stroke-width="7" stroke-dasharray="22 11" opacity=".84" fill="none"/>
<ellipse cx="136" cy="63" rx="14" ry="23" fill="#344149" stroke="#5f6c72"/>
<ellipse cx="138" cy="63" rx="10" ry="17" fill="#0f1518"/>
</g></svg>`;
}
