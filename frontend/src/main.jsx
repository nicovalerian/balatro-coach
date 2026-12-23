import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/host-grotesk/400.css";
import "@fontsource/host-grotesk/500.css";
import App from "./App.jsx";
import { wakeBackend } from "./api/client";
import "./index.css";
import { ThemeProvider } from "./components/theme-provider";

wakeBackend();

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </StrictMode>
);
