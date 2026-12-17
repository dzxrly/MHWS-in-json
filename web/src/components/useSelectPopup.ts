import { ref, watch } from "vue";
import type { useSelectOptions } from "./useSelectOptions";

type PopupProps = {
  menuAnchor?: HTMLElement | null;
  searchable?: boolean;
};

export function useSelectPopup(props: PopupProps, options: ReturnType<typeof useSelectOptions>) {
  const open = ref(false);
  const trigger = ref<HTMLButtonElement>();
  const popup = ref<HTMLDivElement>();
  const list = ref<HTMLDivElement>();
  let unfilteredHeight = 0;

  function show() {
    if (!options.disabled.value) open.value = true;
  }

  function close(restoreFocus = false) {
    open.value = false;
    unfilteredHeight = 0;
    options.reset();
    if (restoreFocus) trigger.value?.focus({ preventScroll: true });
  }

  function positionPopup() {
    const menu = popup.value;
    const items = list.value;
    if (!open.value || !trigger.value || !menu || !items) return;
    const rect = trigger.value.getBoundingClientRect();
    const viewport = window.visualViewport;
    const left = viewport?.offsetLeft ?? 0;
    const top = viewport?.offsetTop ?? 0;
    const width = viewport?.width ?? document.documentElement.clientWidth;
    const height = viewport?.height ?? document.documentElement.clientHeight;
    // The on-screen keyboard can cover the trigger while editing the search field.
    const outsideY = menu.contains(document.activeElement)
      ? rect.bottom <= 0 || rect.top >= document.documentElement.clientHeight
      : rect.bottom <= top || rect.top >= top + height;
    if (!rect.width || !rect.height || outsideY || rect.right <= left || rect.left >= left + width) {
      close();
      return;
    }

    const gutter = 8;
    const gap = 6;
    const horizontal = props.menuAnchor?.getBoundingClientRect() ?? rect;
    const menuWidth = Math.min(Math.max(horizontal.width, props.searchable ? 240 : 176), width - gutter * 2);
    const menuLeft = props.menuAnchor ? horizontal.right - menuWidth : horizontal.left;
    menu.style.width = `${menuWidth}px`;
    menu.style.left = `${Math.max(left + gutter, Math.min(menuLeft, left + width - gutter - menuWidth))}px`;

    const belowStart = Math.max(top + gutter, rect.bottom + gap);
    const aboveEnd = Math.min(top + height - gutter, rect.top - gap);
    const below = top + height - gutter - belowStart;
    const above = aboveEnd - top - gutter;
    const fullHeight = menu.offsetHeight + items.scrollHeight - items.clientHeight;
    // Anchor the search field to the unfiltered top edge when the menu opens upwards.
    if (!options.query.value || !unfilteredHeight) unfilteredHeight = fullHeight;
    const preferredHeight = Math.max(fullHeight, unfilteredHeight);
    const opensUp = below < preferredHeight && above > below;
    menu.dataset.placement = opensUp ? "above" : "below";
    menu.style.maxHeight = `${Math.max(0, opensUp ? above : below)}px`;
    menu.style.top = `${opensUp ? aboveEnd - Math.min(above, preferredHeight) : belowStart}px`;
  }

  watch(options.disabled, disabled => {
    if (disabled && open.value) close();
  });

  watch([open, () => props.menuAnchor], ([isOpen, menuAnchor], _, onCleanup) => {
    const anchor = trigger.value;
    const menu = popup.value;
    if (!isOpen || !anchor || !menu) return;

    const controller = new AbortController();
    const { signal } = controller;
    const outside = (event: Event) => {
      const path = event.composedPath();
      if (!path.includes(anchor) && !path.includes(menu)) close();
    };
    document.addEventListener("pointerdown", outside, { capture: true, signal });
    document.addEventListener("focusin", outside, { capture: true, signal });
    document.addEventListener("animationend", event => {
      if (event.target instanceof Element && event.target.contains(anchor)) positionPopup();
    }, { signal });
    window.addEventListener("scroll", event => {
      if (event.target !== list.value) positionPopup();
    }, { capture: true, signal });
    window.addEventListener("resize", positionPopup, { signal });
    window.visualViewport?.addEventListener("resize", positionPopup, { signal });
    window.visualViewport?.addEventListener("scroll", positionPopup, { signal });
    const observer = new ResizeObserver(positionPopup);
    observer.observe(anchor);
    if (menuAnchor) observer.observe(menuAnchor);
    onCleanup(() => {
      controller.abort();
      observer.disconnect();
    });
  }, { flush: "post" });

  watch([() => open.value && options.groups.value, () => open.value && options.current.value],
    ([groups, current], [previousGroups]) => {
      if (!groups || !list.value) return;
      if (groups !== previousGroups) positionPopup();
      if (!current) return;
      const item = document.getElementById(current.id);
      if (!item) return;
      const items = list.value;
      const top = item.offsetTop;
      const bottom = top + item.offsetHeight;
      if (top < items.scrollTop) items.scrollTop = top;
      else if (bottom > items.scrollTop + items.clientHeight) items.scrollTop = bottom - items.clientHeight;
    }, { flush: "post" });

  return { open, show, close, trigger, popup, list };
}
