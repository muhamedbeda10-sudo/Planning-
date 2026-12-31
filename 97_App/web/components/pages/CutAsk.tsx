"use client";

import { useConfirm } from "hadi-ui";
import { cutAlready } from "@/lib/api";

/** Starts something that lays pieces again. Where the server says that sheets are recorded as cut (page Today), it is asked first
 *  in the server's words: yes starts it all the same, no gives null. The question stands where it is put. */
export function useCutAsk(title: string, yes: string) {
  const [confirm, question] = useConfirm();
  const ask = <T,>(start: (cutOk: boolean) => Promise<T>): Promise<T | null> => start(false).catch(async (e: unknown) => {
    if (!cutAlready(e)) throw e;
    return (await confirm({ title, body: (e as Error).message, confirm: yes, cancel: "Leave them", danger: true })) ? start(true) : null;
  });
  return [ask, question] as const;
}
