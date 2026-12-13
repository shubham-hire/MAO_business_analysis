type IconName =
  | "arrowUpRight"
  | "arrowLeft"
  | "arrowUp"
  | "chevronDown"
  | "alertTriangle"
  | "search"
  | "plus"
  | "check"
  | "pencil";

type IconProps = {
  name: IconName;
  size?: number;
  className?: string;
};

export function Icon({ name, size = 16, className }: IconProps) {
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 20 20",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.5,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true,
    className,
  };

  switch (name) {
    case "arrowUpRight":
      return <svg {...common}><path d="M4 16 16 4M7 4h9v9" /></svg>;
    case "arrowLeft":
      return <svg {...common}><path d="M4 10h15M12 5l-5 5 5 5" /></svg>;
    case "arrowUp":
      return <svg {...common}><path d="M10 16V4M5 9l5-5 5 5" /></svg>;
    case "chevronDown":
      return <svg {...common}><path d="M5 8l5 5 5-5" /></svg>;
    case "alertTriangle":
      return <svg {...common}><path d="M10 3 18 17H2Z" /><path d="M10 8v4M10 15h.01" /></svg>;
    case "search":
      return <svg {...common}><circle cx="9" cy="9" r="5.5" /><path d="m13 13 4 4" /></svg>;
    case "plus":
      return <svg {...common}><path d="M10 4v12M4 10h12" /></svg>;
    case "check":
      return <svg {...common}><path d="m4 10.5 4 4 8-9" /></svg>;
    case "pencil":
      return <svg {...common}><path d="M4 16h12M5 15l1-4L14 3l3 3L9 14l-4 1Z" /></svg>;
  }
}
