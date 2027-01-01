// What is shown in place of a part of the page that stopped (0.133.1). Before, one mistake in drawing a message or a
// file took the whole Hub with it - a white page, the sidebar and the message box gone too - until it was reloaded.
import { Component, type ErrorInfo, type ReactNode } from "react";
import { RotateCw, X } from "lucide-react";
import { navigate } from "../lib/router";
import { copyText } from "../lib/clipboard";                  // (not from ui.tsx: the phone chat page uses this too)

// An update replaces the files a page loads later (the 3D editor, a diagram): the old page asks for names that are gone.
const GONE = /dynamically imported module|importing a module script failed|error loading dynamically/i;

interface Props {
  /** Where the part is: at another address (another chat, another file) it is tried again. */
  at: string;
  /** In place of the main page, the side panel, one thing in a chat - or of everything. */
  kind: "page" | "panel" | "item" | "all";
  onClose?: () => void;
  children: ReactNode;
}
interface State { error: Error | null; where: string; at: string; copied: boolean }

export class Crash extends Component<Props, State> {
  state: State = { error: null, where: "", at: this.props.at, copied: false };

  static getDerivedStateFromError(error: unknown): Partial<State> {
    return { error: error instanceof Error ? error : new Error(String(error)) };
  }

  static getDerivedStateFromProps(props: Props, state: State): Partial<State> | null {
    return props.at === state.at ? null : { at: props.at, error: null, where: "", copied: false };
  }

  componentDidCatch(_error: unknown, info: ErrorInfo) {
    this.setState({ where: info.componentStack ?? "" });
  }

  copy = async () => {
    const { error, where } = this.state;
    const text = [`${new Date().toISOString()} ${location.pathname}`, navigator.userAgent, String(error),
      error?.stack ?? "", where].join("\n").slice(0, 8000);
    if (await copyText(text)) this.setState({ copied: true });
  };

  render() {
    const { error, copied } = this.state;
    if (!error) return this.props.children;
    const { kind, onClose } = this.props;
    const gone = GONE.test(error.message);
    const copy = <button className={kind === "item" ? "btn small" : "btn"} onClick={this.copy}>{copied ? "Copied" : "Copy the error"}</button>;
    if (kind === "item") return (
      <div className="notice fault crash-item" role="alert"><span className="lamp" data-state="fault" aria-hidden />
        <span className="grow">{gone ? "The Hub was updated. Reload the page to see this."
          : <>This could not be shown: {error.message || String(error)}</>}</span>
        {gone ? <button className="btn small" onClick={() => location.reload()}>Reload</button> : copy}</div>
    );
    const what = (
      <div className="crash" role="alert">
        <h2>{gone ? "The Hub was updated" : kind === "panel" ? "This panel stopped" : "This page stopped"}</h2>
        <p>{gone ? "This page is from before the update and cannot load the rest of itself. Reload it to go on."
          : "Something in it could not be shown. None of your chats and files were changed by it."}</p>
        {!gone && <pre className="crash-why">{String(error.message || error)}</pre>}
        <div className="row wrap">
          <button className="btn primary" onClick={() => location.reload()}><RotateCw size={16} /> Reload the page</button>
          {!gone && <button className="btn" onClick={() => this.setState({ error: null })}>Try again</button>}
          {!gone && copy}
          {kind === "page" && <button className="btn" onClick={() => navigate("/")}>New chat</button>}
          {onClose && <button className="btn" onClick={onClose}><X size={16} /> Close</button>}
        </div>
      </div>
    );
    if (kind === "panel") return <aside className="panel" aria-label="Side panel"><div className="panel-body">{what}</div></aside>;
    return kind === "all" ? <main className="signin">{what}</main> : <div className="main"><div className="scroll"><div className="page">{what}</div></div></div>;
  }
}
