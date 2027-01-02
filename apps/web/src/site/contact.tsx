import { useEffect, useState } from "preact/hooks";
import { serverSettings } from "../lib/api";

export const ISSUES = "https://github.com/edisontaimu9-ui/cnr/issues";

/** How to reach us. The address is the server's, so it is not in the code. */
export function Contact() {
  const [email, setEmail] = useState("");
  useEffect(() => { void serverSettings().then((s) => setEmail(s.contact ?? ""), () => undefined); }, []);
  return email ? <>Email <a href={`mailto:${email}`}>{email}</a>, or open an issue on <a href={ISSUES}>GitHub</a>.</> : <>Open an issue on <a href={ISSUES}>GitHub</a>.</>;
}
