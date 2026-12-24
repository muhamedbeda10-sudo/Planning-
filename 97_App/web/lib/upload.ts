/** The largest file the planner takes: the server's limit (app.py MAX_BODY, L005). The server closes the connection on a
 *  larger one, which a browser shows as "no answer", so the screen says it before it sends. */
export const MAX_UPLOAD_MB = 30;

/** why this file is not sent, else null */
export const tooLarge = (f: { name: string; size: number }): string | null =>
  f.size <= MAX_UPLOAD_MB * 1024 * 1024 ? null
    : `File ${f.name} is ${Math.ceil(f.size / 1024 / 1024)} MB; the planner takes files up to ${MAX_UPLOAD_MB} MB. Check that it is the right file`;
