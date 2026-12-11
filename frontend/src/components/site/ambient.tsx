/**
 * Global Pearl Glass environment: a pearl base with three slowly drifting light fields (sage, mist blue, sand), a soft
 * veil and very faint grain. Pure CSS (transform-only keyframes, 19–25 s cycles), behind everything, never interactive;
 * static under prefers-reduced-motion and hidden when printing (globals.css).
 */
export function AmbientBackground() {
  return (
    <div className="ambient" aria-hidden>
      <div className="ambient__blob ambient__blob--sage" />
      <div className="ambient__blob ambient__blob--mist" />
      <div className="ambient__blob ambient__blob--sand" />
      <div className="ambient__veil" />
      <div className="ambient__grain" />
    </div>
  );
}
