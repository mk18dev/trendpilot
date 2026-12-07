import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode };
type State = { error: Error | null };

/**
 * A render error in one screen must not blank the whole app: the shell keeps
 * its header and the user gets a real way back. The panel is plain HTML so it
 * still renders when the component tree is broken.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // The only place the app is allowed to log: a real crash, with context.
    console.error("render failed", error.message, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div className="crash" role="alert">
        <b>این صفحه بالا نیامد</b>
        <p>خطای نمایش رخ داد؛ داده‌های ذخیره‌شده دست نخورده‌اند.</p>
        <code>{error.message}</code>
        <div className="crash-actions">
          <button type="button" onClick={() => this.setState({ error: null })}>
            تلاش دوباره
          </button>
          <button type="button" onClick={() => window.location.reload()}>
            بارگذاری کامل
          </button>
        </div>
      </div>
    );
  }
}
