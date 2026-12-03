"use client";

import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { CircleCheck, OctagonAlert, X } from "lucide-react";

type ToastMsg = { id: number; text: string; bad: boolean };
const Ctx = createContext<(text: string, bad?: boolean) => void>(() => {});

/** Short notes in the corner (a build started, a file could not be read). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [list, setList] = useState<ToastMsg[]>([]);
  const close = useCallback((id: number) => setList((l) => l.filter((t) => t.id !== id)), []);
  const push = useCallback((text: string, bad = false) => {
    const id = Date.now() + Math.random();
    setList((l) => [...l.slice(-3), { id, text, bad }]);
    window.setTimeout(() => close(id), bad ? 8000 : 4000);
  }, [close]);
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="toast-stack" aria-live="polite">
        {list.map((t) => (
          <div key={t.id} className={`toast ${t.bad ? "toast-bad" : ""}`} role={t.bad ? "alert" : "status"}>
            {t.bad ? <OctagonAlert size={16} className="text-bad-fg shrink-0 mt-0.5" aria-hidden /> : <CircleCheck size={16} className="text-ok-fg shrink-0 mt-0.5" aria-hidden />}
            <span className="flex-1 min-w-0 break-words">{t.text}</span>
            <button type="button" className="icon-btn !w-6 !h-6" aria-label="Close" onClick={() => close(t.id)}><X size={13} aria-hidden /></button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);
