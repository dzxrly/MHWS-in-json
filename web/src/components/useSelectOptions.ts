import { computed, ref, shallowRef, watch, type Ref } from "vue";
import { searchMatcher } from "./search";

export type SelectOption<T> = {
  label: string;
  value: T;
  group?: string;
  disabled?: boolean;
};

type SelectProps<T> = {
  options: readonly SelectOption<T>[];
  disabled?: boolean;
  searchable?: boolean;
};

export function useSelectOptions<T>(props: SelectProps<T>, model: Ref<T>, listId: string) {
  const query = ref("");
  const activeValue = shallowRef<T>();
  const selected = computed(() => props.options.find(option => option.value === model.value));
  // Filtering to zero matches must leave the input available for editing.
  const disabled = computed(() => props.disabled || !props.options.some(option => !option.disabled));
  const visible = computed(() => {
    const matches = props.searchable && query.value ? searchMatcher(query.value) : undefined;
    return props.options.flatMap((option, index) =>
      matches && !matches(option.label) ? [] : [{ ...option, id: `${listId}-${index}` }]
    );
  });
  const groups = computed(() => {
    const result: { label?: string; options: typeof visible.value }[] = [];
    for (const option of visible.value) {
      const group = result.at(-1);
      if (group && group.label === option.group) group.options.push(option);
      else result.push({ label: option.group, options: [option] });
    }
    return result;
  });

  const enabled = computed(() => visible.value.filter(option => !option.disabled));
  const active = computed(() => activeValue.value === undefined
    ? undefined
    : enabled.value.find(option => option.value === activeValue.value));
  // Scroll and Enter have a default target. Only explicit navigation sets aria-activedescendant.
  const cursor = computed(() => active.value ?? enabled.value.find(option => option.value === model.value));
  const current = computed(() => cursor.value ?? enabled.value.at(0));

  let prefix = "";
  let lastKeyTime = 0;

  function typeAhead(key: string, time: number) {
    const letter = key.toLocaleLowerCase();
    prefix = time - lastKeyTime < 500 ? prefix + letter : letter;
    lastKeyTime = time;
    const cycling = [...prefix].every(char => char === letter);
    const start = cycling && cursor.value ? enabled.value.indexOf(cursor.value) + 1 : 0;
    const choices = enabled.value;
    return [...choices.slice(start), ...choices.slice(0, start)].find(option =>
      option.label.trimStart().toLocaleLowerCase().startsWith(cycling ? letter : prefix)
    );
  }

  function navigate(event: KeyboardEvent, open: boolean) {
    const choices = enabled.value;
    const { key } = event;
    let next;
    if (key === "Home" || key === "End") {
      next = choices.at(key === "Home" ? 0 : -1);
    } else if (key === "ArrowDown" || key === "ArrowUp") {
      const down = key === "ArrowDown";
      if (!cursor.value) next = choices.at(down ? 0 : -1);
      else if (!open) next = cursor.value;
      else next = choices[choices.indexOf(cursor.value) + (down ? 1 : -1)] ?? cursor.value;
    } else if (!props.searchable && key.length === 1 && !event.altKey) {
      next = typeAhead(key, event.timeStamp);
      if (!next) return false;
    } else {
      return false;
    }
    event.preventDefault();
    activeValue.value = next?.value;
    return true;
  }

  watch(query, () => { activeValue.value = undefined; }, { flush: "sync" });

  function reset() {
    prefix = "";
    query.value = "";
    activeValue.value = undefined;
  }

  return { query, selected, disabled, groups, active, current, navigate, reset };
}
