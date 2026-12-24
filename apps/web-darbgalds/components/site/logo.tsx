/** The mark in the colour of the text around it. */
export default function Logo({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <path
        fill="currentColor"
        d="M3 3h18v5H8v13H3zm8 8h18v18H11v-5h13V16H11z"
      />
    </svg>
  );
}
