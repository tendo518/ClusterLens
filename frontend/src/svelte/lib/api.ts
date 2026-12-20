import { createApi } from "../../api.ts";
import { createAuth, consumeUrlToken, AuthError } from "../../auth.ts";

export { AuthError, consumeUrlToken };
export const auth = createAuth({
  local: () => localStorage,
  session: () => sessionStorage,
  onSharedChange: () => location.reload(),
});
export const api = createApi({
  auth,
  fetch: (...args) => window.fetch(...args),
  onUnauthorized: () => location.reload(),
});
