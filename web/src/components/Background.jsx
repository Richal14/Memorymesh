// The dark background with slowly drifting purple / pink / cyan glow blobs.
// All the movement is plain CSS (see .blob in index.css), so it costs almost nothing.
export default function Background() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div className="blob blob-purple" />
      <div className="blob blob-pink" />
      <div className="blob blob-cyan" />
      <div className="grid-overlay absolute inset-0" />
    </div>
  )
}
