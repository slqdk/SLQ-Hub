// Small building blocks: lamps, menus, modals, switches, toasts.
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { X } from "lucide-react";
import { navigate } from "../lib/router";
import { useApp } from "../state";

export type LampState = "run" | "wait" | "act" | "fault" | "off";

export function Lamp({ state, size, pulse, title }: { state: LampState; size?: "sm" | "lg"; pulse?: boolean;
  title?: string }) {
  return <span className={`lamp ${size ?? ""} ${pulse ? "pulse" : ""}`} data-state={state} title={title}
    role={title ? "img" : undefined} aria-label={title} aria-hidden={title ? undefined : true} />;
}

export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" className={className}>
      <rect width="64" height="64" rx="14" fill="#3a4145" />
      <circle cx="32" cy="32" r="19" fill="#262b2e" />
      <circle cx="32" cy="32" r="17" fill="none" stroke="#9aa3a6" strokeWidth="2.5" />
      <circle className="logo-lens" cx="32" cy="32" r="12" fill="#3fb950" />
      <circle className="logo-glint" cx="28" cy="28" r="4" fill="#b8f0c2" opacity=".75" />
    </svg>
  );
}

/** 0.123.0: the one button that sets the Hub to work - pictures, a clip, a voice, a line, an effect, music, a
 *  storyboard, a film, portraits, a post, captions, a LoRA. Søren: "Action knapperne der får huben til at arbejde skal
 *  have samme logo og text. 'Produce Now'. Det gælder over det hele." The Hub's logo - its lamp lit while the button
 *  can be pressed, grey while it cannot - and always the same words; `what` says what it makes (on hover, and to a
 *  screen reader), `reason` why it cannot be pressed now (the line under it says so too, where the page has one).
 *  `confirmText`: a second press first, for one that replaces work (a new storyboard, a training from the start). */
export function ProduceButton({ onClick, what, reason, disabled, confirmText, large }: { onClick: () => void;
  what: string; reason?: string; disabled?: boolean; confirmText?: string; large?: boolean }) {
  const off = !!disabled || !!reason;
  const className = `btn produce${large ? "" : " small"}`;
  const label = reason || `Produce Now: ${what}`;
  const body = <><Logo className="hub-logo" /> Produce Now</>;
  if (confirmText) return <ConfirmButton className={className} disabled={off} confirmText={confirmText} label={label}
    onConfirm={onClick}>{body}</ConfirmButton>;
  return <button type="button" className={className} disabled={off} title={label} aria-label={label}
    onClick={onClick}>{body}</button>;
}

export function Modal({ title, onClose, children, footer, wide }: { title: string; onClose: () => void;
  children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const on = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [onClose]);
  return (
    <div className="backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

/** A button with a drop-down menu; the menu closes on any click outside or on an item. */
/** A fixed menu's place, moved back onto the screen by `shift` - by its left or right, not a transform: a transform
 *  would make a menu inside it (the 3D editor's folded groups) place itself by this one instead of the screen. */
function fixedAt(place: CSSProperties | null, shift: number): CSSProperties {
  if (!place) return { visibility: "hidden" };
  return { ...place, left: typeof place.left === "number" ? place.left + shift : place.left,
    right: typeof place.right === "number" ? place.right - shift : place.right };
}

export function MenuButton({ label, children, up, right, className, title, disabled, anchorClassName, menuClassName, fixed }: {
  label: ReactNode; children: (close: () => void) => ReactNode; up?: boolean; right?: boolean; className?: string;
  title?: string; disabled?: boolean; anchorClassName?: string; menuClassName?: string;
  /** Placed on the screen, not in its box - in a box that scrolls (the 3D editor's ribbon) it would be cut off. */
  fixed?: boolean }) {
  const [open, setOpen] = useState(false);
  const [shift, setShift] = useState(0);
  const [place, setPlace] = useState<CSSProperties | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (!open || !fixed || !ref.current) {
      setPlace(null);
      return;
    }
    const r = ref.current.getBoundingClientRect();
    const across = right ? { right: window.innerWidth - r.right, left: "auto" } : { left: r.left };
    setPlace(up ? { position: "fixed", bottom: window.innerHeight - r.top + 6, top: "auto", ...across }
      : { position: "fixed", top: r.bottom + 6, bottom: "auto", ...across });
  }, [open, fixed, up, right]);
  useEffect(() => {                                    // a fixed menu would stay behind when its button scrolls away
    if (!open || !fixed) return;
    const off = (e: Event) => {
      if (e.type === "scroll" && menu.current && e.target instanceof Node && menu.current.contains(e.target)) return;
      setOpen(false);
    };
    window.addEventListener("scroll", off, true);
    window.addEventListener("resize", off);
    return () => {
      window.removeEventListener("scroll", off, true);
      window.removeEventListener("resize", off);
    };
  }, [open, fixed]);
  // A menu that would run past the edge of the screen (a chip near the right on a phone) moves back in.
  useLayoutEffect(() => {
    if (!open || !menu.current || (fixed && !place)) {
      setShift(0);
      return;
    }
    const r = menu.current.getBoundingClientRect();
    const margin = 8;
    // The visible width: on a phone an overflowing menu widens the layout viewport (innerWidth) itself.
    const width = Math.min(window.innerWidth, document.documentElement.clientWidth || Infinity,
      window.visualViewport?.width ?? Infinity);
    let dx = 0;
    if (r.right > width - margin) dx = width - margin - r.right;
    if (r.left + dx < margin) dx = margin - r.left;
    setShift(dx);
  }, [open, fixed, place]);
  useEffect(() => {
    if (!open) return;
    const on = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", on);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("mousedown", on);
      document.removeEventListener("keydown", key);
    };
  }, [open]);
  return (
    <div className={`menu-anchor${anchorClassName ? ` ${anchorClassName}` : ""}`} ref={ref}>
      <button type="button" className={className ?? "picker"} onClick={() => setOpen((o) => !o)} aria-haspopup="menu"
        aria-expanded={open} title={title} disabled={disabled}>
        {label}
      </button>
      {open && <div ref={menu} className={`menu ${up ? "up" : "down"} ${right ? "right" : ""} ${menuClassName ?? ""}`} role="menu"
        style={fixed ? fixedAt(place, shift) : shift ? { transform: `translateX(${shift}px)` } : undefined}>
        {children(() => setOpen(false))}
      </div>}
    </div>
  );
}

export function Switch({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void;
  label: string; disabled?: boolean }) {
  return (
    <label className="switch">
      <input type="checkbox" role="switch" checked={checked} disabled={disabled} aria-label={label}
        onChange={(e) => onChange(e.target.checked)} />
      <span />
    </label>
  );
}

export function SwitchRow({ checked, onChange, title, children, disabled }: { checked: boolean;
  onChange: (v: boolean) => void; title: string; children?: ReactNode; disabled?: boolean }) {
  return (
    <div className="row" style={{ alignItems: "flex-start", gap: 12 }}>
      <Switch checked={checked} onChange={onChange} label={title} disabled={disabled} />
      <div className="grow">
        <div style={{ fontWeight: 600 }}>{title}</div>
        {children && <div className="muted small">{children}</div>}
      </div>
    </div>
  );
}

/** A tab strip; on a phone it scrolls sideways, so the chosen tab is scrolled into view. */
/** sub (0.65.0): a tab's own parts under the tabs (Settings -> Models: Language, Images, LoRAs ...) - smaller, and
 *  they wrap rather than scroll, so on a phone all of them show. */
export function Tabs<T extends string>({ tabs, value, onChange, sub }: { tabs: { id: T; label: ReactNode }[];
  value: T; onChange: (v: T) => void; sub?: boolean }) {
  const strip = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = strip.current;
    const tab = el?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!el || !tab) return;
    const r = tab.getBoundingClientRect();
    const c = el.getBoundingClientRect();
    if (r.left < c.left) el.scrollLeft -= c.left - r.left + 8;
    else if (r.right > c.right) el.scrollLeft += r.right - c.right + 8;
  }, [value]);
  return (
    <div className={sub ? "tabs sub" : "tabs"} role="tablist" ref={strip}>
      {tabs.map((t) => (
        <button key={t.id} className="tab" role="tab" aria-selected={t.id === value} onClick={() => onChange(t.id)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

// A notice put off with Later comes back the next day (0.133.0), in this browser.
const LATER_KEY = "hub.notices.later";
const today = () => new Date().toDateString();

function readLater(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(LATER_KEY) ?? "{}") ?? {};
  } catch {
    return {};
  }
}

export function Toasts() {
  const { toasts, dismiss, updated, notices, auth } = useApp();
  const [later, setLater] = useState<string | null>(null);
  const [off, setOff] = useState(readLater);
  const putOff = (id: string) => {
    const next = { ...readLater(), [id]: today() };
    setOff(next);
    try {
      localStorage.setItem(LATER_KEY, JSON.stringify(next));
    } catch { /* private mode: until the page is loaded again */ }
  };
  const due = auth?.signedIn ? notices.filter((n) => off[`${n.id}:${n.level}`] !== today()) : [];
  return (<>
    {due.length > 0 && <div className="toasts notices" aria-live="polite">
      {due.map((n) => (
        <div key={n.id} className="toast notice" role="status">
          <Lamp state={n.level} />
          <div className="grow">{n.text}</div>
          <div className="row">
            <button className="btn small" onClick={() => navigate({ name: "settings", tab: "system" })}>Show</button>
            <button className="btn small" onClick={() => putOff(`${n.id}:${n.level}`)}>Later</button>
          </div>
        </div>
      ))}
    </div>}
    <div className="toasts" aria-live="polite">
      {updated && later !== updated && (
        <div className="toast update" role="status">
          <Lamp state="act" />
          <div className="grow">SLQ Hub was updated to {updated}. Reload the page to get the new version.</div>
          <button className="btn small" onClick={() => window.location.reload()}>Reload</button>
          <button className="icon-btn small" style={{ color: "inherit" }} onClick={() => setLater(updated)}
            aria-label="Later"><X size={14} /></button>
        </div>
      )}
      {toasts.map((t) => (
        <div key={t.id} className="toast" role={t.kind === "fault" ? "alert" : "status"}>
          <Lamp state={t.kind === "fault" ? "fault" : t.kind === "run" ? "run" : "off"} />
          <div className="grow">{t.text}</div>
          {t.action && <button className="btn small" onClick={() => { dismiss(t.id); t.action!.run(); }}>
            {t.action.label}</button>}
          <button className="icon-btn small" style={{ color: "inherit" }} onClick={() => dismiss(t.id)}
            aria-label="Dismiss"><X size={14} /></button>
        </div>
      ))}
    </div>
  </>);
}

/** Two clicks to do something that cannot be undone. */
/** A button that asks once more: the first click shows confirmText (an icon
 *  button widens for it, see .armed), the second does it. */
export function ConfirmButton({ onConfirm, children, confirmText = "Click again to confirm", className = "btn danger small",
  disabled, label }: { onConfirm: () => void; children: ReactNode; confirmText?: string; className?: string;
  disabled?: boolean; label?: string }) {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!armed) return;
    const t = window.setTimeout(() => setArmed(false), 3500);
    return () => window.clearTimeout(t);
  }, [armed]);
  return (
    <button type="button" className={`${className}${armed ? " armed" : ""}`} disabled={disabled}
      aria-label={armed ? undefined : label} title={armed ? undefined : label}
      onClick={() => (armed ? (setArmed(false), onConfirm()) : setArmed(true))}>
      {armed ? confirmText : children}
    </button>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="list-empty">{children}</div>;
}

export function useInterval(fn: () => void, ms: number | null) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (ms == null) return;
    const t = window.setInterval(() => ref.current(), ms);
    return () => window.clearInterval(t);
  }, [ms]);
}

export { copyText } from "../lib/clipboard";
