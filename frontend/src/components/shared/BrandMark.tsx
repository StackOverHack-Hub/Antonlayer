export function BrandMark({
  collapsed = false,
}: {
  collapsed?: boolean;
}) {
  return (
    <span className="al-brand">
      <svg
        width="28"
        height="28"
        viewBox="0 0 32 32"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <rect
          x="1"
          y="1"
          width="30"
          height="30"
          rx="7"
          fill="#13382e"
          stroke="rgba(217, 237, 171, 0.32)"
          strokeWidth="1.2"
        />
        <path
          d="M9 23.5L16 8.5L23 23.5"
          stroke="#d9edab"
          strokeWidth="2.1"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M11.6 18.2H20.4"
          stroke="#d9edab"
          strokeWidth="2.1"
          strokeLinecap="round"
        />
        <circle cx="16" cy="8.5" r="2" fill="#d9edab" />
      </svg>
      {!collapsed && (
        <span className="al-brand-wordmark">
          antonlayer<span className="al-brand-dot">.</span>
        </span>
      )}
    </span>
  );
}
