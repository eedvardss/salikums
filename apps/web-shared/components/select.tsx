"use client";

import { useState } from "react";
import * as SelectPrimitive from "@radix-ui/react-select";
import { Check, ChevronDown, ChevronUp } from "lucide-react";

export type SelectOption = {
  value: string;
  label: string;
  triggerLabel?: string;
  disabled?: boolean;
};

type SelectProps = {
  label: string;
  value: string;
  options: SelectOption[];
  onValueChange: (value: string) => void;
  showLabel?: boolean;
  disabled?: boolean;
  /** The option under the pointer or keyboard focus while open; null when the menu closes. */
  onHighlight?: (value: string | null) => void;
};

/** Shared single-select: compact trigger, portalled menu, native-like keyboard support. */
export default function Select({
  label,
  value,
  options,
  onValueChange,
  showLabel = false,
  disabled = false,
  onHighlight,
}: SelectProps) {
  const [highlight, setHighlight] = useState<{
    top: number;
    height: number;
  } | null>(null);
  const selected = options.find((option) => option.value === value);
  return (
    <SelectPrimitive.Root
      value={value}
      onValueChange={onValueChange}
      disabled={disabled || options.length === 0}
      onOpenChange={(open) => {
        setHighlight(null);
        if (!open) onHighlight?.(null);
      }}
    >
      <SelectPrimitive.Trigger
        className="atlas-select-trigger"
        aria-label={label}
      >
        {showLabel && (
          <span className="atlas-select-prefix" aria-hidden="true">
            {label}
          </span>
        )}
        <span className="atlas-select-value">
          {/* Reserve the longest label's width so selections do not shift adjacent controls. */}
          {options.map((option) => (
            <span
              className="atlas-select-measure"
              aria-hidden="true"
              key={option.value}
            >
              {option.triggerLabel || option.label}
            </span>
          ))}
          <span className="atlas-select-current">
            <SelectPrimitive.Value placeholder="Izvēlēties">
              {selected?.triggerLabel || selected?.label}
            </SelectPrimitive.Value>
          </span>
        </span>
        <SelectPrimitive.Icon className="atlas-select-chevron">
          <ChevronDown size={14} />
        </SelectPrimitive.Icon>
      </SelectPrimitive.Trigger>
      <SelectPrimitive.Portal>
        <SelectPrimitive.Content
          className="atlas-select-menu"
          position="popper"
          sideOffset={6}
          collisionPadding={12}
          align="start"
        >
          <SelectPrimitive.ScrollUpButton className="atlas-select-scroll">
            <ChevronUp size={14} />
          </SelectPrimitive.ScrollUpButton>
          <SelectPrimitive.Viewport
            className="atlas-select-viewport"
            data-moving-highlight={highlight ? "true" : undefined}
          >
            {highlight && (
              <span
                className="atlas-select-highlight"
                aria-hidden="true"
                style={{
                  height: highlight.height,
                  transform: `translateY(${highlight.top}px)`,
                }}
              />
            )}
            {options.map((option) => (
              <SelectPrimitive.Item
                key={option.value}
                value={option.value}
                disabled={option.disabled}
                textValue={option.label}
                className="atlas-select-option"
                onFocus={(event) => {
                  setHighlight({
                    top: event.currentTarget.offsetTop,
                    height: event.currentTarget.offsetHeight,
                  });
                  onHighlight?.(option.value);
                }}
              >
                <SelectPrimitive.ItemText>
                  {option.label}
                </SelectPrimitive.ItemText>
                <span className="atlas-select-check">
                  <SelectPrimitive.ItemIndicator>
                    <Check size={14} />
                  </SelectPrimitive.ItemIndicator>
                </span>
              </SelectPrimitive.Item>
            ))}
          </SelectPrimitive.Viewport>
          <SelectPrimitive.ScrollDownButton className="atlas-select-scroll">
            <ChevronDown size={14} />
          </SelectPrimitive.ScrollDownButton>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  );
}
