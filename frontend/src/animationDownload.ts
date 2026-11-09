// HIPPARCHUS: "Download as animation" in the image player. The server builds the GIF (or MP4, when ffmpeg is installed there) from the same epoch images
// the player shows, with the date burned into each frame. Pure helpers, no runtime imports (tests/animationDownload.test.mjs transpiles this file alone).
export type AnimationFormat = "gif" | "mp4";

// Builds the download address of the animation for a format and speed.
export function animationUrl(api: string, analysisId: string, format: AnimationFormat, speed: number, showFlagged: boolean): string {
  return `${api}/analysis/${analysisId}/animation.${format}?speed=${encodeURIComponent(String(speed))}&flagged=${showFlagged ? "true" : "false"}`;
}

/** What the person is told when the server could not make the file; the status codes are those of GET /analysis/{id}/animation.{gif,mp4}. */
export function animationError(format: AnimationFormat, status: number): string {
  if (status === 501) return "The MP4 needs ffmpeg, which is not installed on this server. Use the GIF instead.";
  if (status === 409) return "An animation needs at least two frames, and this series has fewer.";
  return `The ${format.toUpperCase()} could not be made (server answered ${status}).`;
}

export const ANIMATION_LABEL = "Download as animation";
export const ANIMATION_HINT = "The frames of the player in time order, at the chosen speed, with the date on each frame. GIF; an MP4 where the server has ffmpeg.";
