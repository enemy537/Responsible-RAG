/**
 * Official University of Calgary horizontal logo, white-only version (for dark
 * backgrounds), unaltered. The file's transparent margin is the required clear
 * space; at 176px the artwork itself is ~143px wide, above the 140px digital minimum.
 * The margin is ~16px a side at this size: callers may pull the artwork onto their
 * text column with a negative margin, keeping the rest of the clear space around it.
 */
export function UofCLogo({ className = '' }: { className?: string }) {
  return (
    <img
      src="/Logo_Horz_White.png"
      alt="University of Calgary"
      width={176}
      height={71}
      className={`block h-auto w-[176px] max-w-none ${className}`}
    />
  );
}
