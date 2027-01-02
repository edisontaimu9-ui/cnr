import { useEffect, useState } from "preact/hooks";
import { serverSettings } from "../lib/api";

/** How to reach us. The address is the server's, so it is not in the code. */
export function Contact() {
  const [email, setEmail] = useState("");
  useEffect(() => { void serverSettings().then((s) => setEmail(s.contact ?? ""), () => undefined); }, []);
  return email ? <>Email <a href={`mailto:${email}`}>{email}</a>.</> : <>Write to us on the pages under "Follow", at the foot of this page.</>;
}
