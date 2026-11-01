import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export interface PaletteTab {
  id: string;
  label: string;
}

interface PaletteValue {
  open: boolean;
  setOpen(v: boolean): void;
  registerAssistant(open: (() => void) | null): void;
  registerTabs(tabs: PaletteTab[] | null): void;
  /** Read by the palette to build its commands. */
  assistant: (() => void) | null;
  tabs: PaletteTab[];
}

const PaletteContext = createContext<PaletteValue | null>(null);

export function PaletteProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [assistant, setAssistant] = useState<(() => void) | null>(null);
  const [tabs, setTabs] = useState<PaletteTab[]>([]);

  const registerAssistant = useCallback((fn: (() => void) | null) => setAssistant(() => fn), []);
  const registerTabs = useCallback((t: PaletteTab[] | null) => setTabs(t ?? []), []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen(true);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const value = useMemo(
    () => ({ open, setOpen, registerAssistant, registerTabs, assistant, tabs }),
    [open, registerAssistant, registerTabs, assistant, tabs],
  );
  return <PaletteContext.Provider value={value}>{children}</PaletteContext.Provider>;
}

export function usePalette(): PaletteValue {
  const ctx = useContext(PaletteContext);
  if (!ctx) throw new Error("usePalette must be used inside PaletteProvider");
  return ctx;
}
