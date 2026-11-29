// Bewegung: ein einziger gestalteter Moment (die Startsequenz) mit GSAP und
// weiches Scrollen mit Lenis.
//
// Bewusst sparsam: Alarmliste und Detailansicht sieht man viele Male am Tag —
// dort wäre jede Einblendung nur Wartezeit. Bewegt wird, was selten kommt.
// Fehlen die Bibliotheken oder will jemand keine Bewegung (Systemeinstellung),
// passiert hier nichts; die App funktioniert identisch.

const gsap = window.gsap;
const ruhig = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

if (window.Lenis && !ruhig) {
  const lenis = new window.Lenis({ lerp: 0.12 });
  const schritt = (zeit) => {
    lenis.raf(zeit);
    requestAnimationFrame(schritt);
  };
  requestAnimationFrame(schritt);
}

if (gsap && !ruhig) {
  const anmeldung = document.getElementById("ansichtAnmeldung");

  // Startsequenz der Anmeldung: Foto setzt sich, die Zeilen kommen von
  // den Seiten, Text und Formular von unten. `fromTo` mit festen Endwerten
  // statt `from`: Startet die Sequenz erneut, während sie noch läuft, nähme
  // `from` den halb eingeblendeten Zustand als Ziel — und alles bliebe blass.
  let sequenz = null;
  function spieleAnmeldung() {
    sequenz?.kill();
    const ziel = { opacity: 1, x: 0, y: 0, scale: 1 };
    sequenz = gsap
      .timeline({ defaults: { ease: "expo.out" } })
      // Das Foto „setzt sich": leicht vergrößert und dunkel, dann ruhig an seinen Platz.
      .fromTo(".buehne__bild", { scale: 1.06, opacity: 0 }, { ...ziel, duration: 1.8 })
      .fromTo(".buehne__zeile--oben", { x: -48, opacity: 0 }, { ...ziel, duration: 1.2 }, 0.2)
      .fromTo(".buehne__zeile--unten", { x: 48, opacity: 0 }, { ...ziel, duration: 1.2 }, 0.32)
      .fromTo(
        [".buehne__text", ".anmeldekarte"],
        { y: 24, opacity: 0 },
        { ...ziel, duration: 1, stagger: 0.08 },
        0.5,
      );
    // Sicherung: Bremst der Browser die Animation (Hintergrund-Tab,
    // Vorschaubild), steht nach 3 s trotzdem alles sichtbar da.
    const diese = sequenz;
    setTimeout(() => diese.progress(1), 3000);
  }

  // Die App blendet Ansichten über `hidden` um. Nur beim Wechsel von
  // versteckt zu sichtbar abspielen — auch nach einem Abmelden.
  let warSichtbar = !anmeldung.hidden;
  new MutationObserver(() => {
    if (!anmeldung.hidden && !warSichtbar) spieleAnmeldung();
    warSichtbar = !anmeldung.hidden;
  }).observe(anmeldung, { attributes: true, attributeFilter: ["hidden"] });
  if (warSichtbar) spieleAnmeldung();
}
