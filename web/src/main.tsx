import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles/app.css";
import "./styles/touch.css";

const root = document.getElementById("root");
if (!root) throw new Error("missing #root");

createRoot(root).render(<App />);

if ("serviceWorker" in navigator && window.location.protocol !== "file:") {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  });
}
