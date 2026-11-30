import { useTheme } from "../../state/theme";
import { Icon } from "../shared/Icon";

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const nextLabel =
    theme === "light" ? "Switch to dark theme" : "Switch to light theme";

  return (
    <button
      type="button"
      className="al-theme-btn"
      onClick={toggleTheme}
      aria-label={nextLabel}
      title={nextLabel}
    >
      <Icon name={theme === "light" ? "moon" : "sun"} size={15} />
    </button>
  );
}
