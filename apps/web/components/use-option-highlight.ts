import { useEffect, useRef, useState } from "react";

/** Accent- and case-insensitive form of Latvian text for option matching. */
export const foldText = (value: string) =>
  value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLocaleLowerCase("lv");

/**
 * The highlighted option of an open combobox list (`list` holds options with
 * `data-index`): arrow keys move it and keep it scrolled into view, while
 * pointer hover moves it without scrolling.
 */
export function useOptionHighlight(open: boolean) {
  const list = useRef<HTMLDivElement>(null);
  const keyboard = useRef(false);
  const [active, setActive] = useState(-1);
  useEffect(() => {
    if (keyboard.current && open && active >= 0)
      list.current
        ?.querySelector(`[data-index="${active}"]`)
        ?.scrollIntoView({ block: "nearest" });
  }, [active, open]);
  return {
    list,
    active,
    setActive,
    step(key: "ArrowDown" | "ArrowUp", count: number) {
      keyboard.current = true;
      setActive((index) =>
        count
          ? key === "ArrowDown"
            ? Math.min(index + 1, count - 1)
            : Math.max(index - 1, 0)
          : -1,
      );
    },
    hover(index: number) {
      keyboard.current = false;
      setActive(index);
    },
  };
}
