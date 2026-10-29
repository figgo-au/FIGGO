// Small helpers shared by forms.

// Which message an input should point screen readers at: its error if it has one, else
// its hint (FormField gives them the ids `${id}-error` and `${id}-hint`).
export const describedBy = (id: string, error?: string, hint?: string) =>
  error ? `${id}-error` : hint ? `${id}-hint` : undefined
