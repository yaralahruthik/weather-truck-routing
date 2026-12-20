import { Combobox } from "@base-ui/react/combobox";
import { MapPin } from "lucide-react";
import { useEffect, useState } from "react";

import { useSuggestPlaces } from "@/api/generated/api";
import { Label } from "@/components/ui/label";

export interface ChosenPlace {
  label: string;
  /** Latitude, then longitude, as in the URL. */
  at: string;
}

interface PlaceFieldProps {
  id: string;
  label: string;
  value: ChosenPlace | null;
  onChange: (place: ChosenPlace | null) => void;
  error: string | undefined;
}

const MIN_LENGTH = 3;
const DEBOUNCE_MS = 300;

/** Finds a place by name or address. Only a suggestion can be chosen, never loose text. */
export function PlaceField({ id, label, value, onChange, error }: PlaceFieldProps) {
  const [text, setText] = useState(value?.label ?? "");
  const query = useDebounced(text.trim(), DEBOUNCE_MS);
  const isSearching = query.length >= MIN_LENGTH && query !== value?.label;
  const places = useSuggestPlaces({ text: query }, { query: { enabled: isSearching } });
  const found: ChosenPlace[] = isSearching
    ? (places.data?.places ?? []).map((p) => ({ label: p.label, at: `${p.lat},${p.lon}` }))
    : [];

  let status = "";
  if (text.trim().length < MIN_LENGTH) status = `Type at least ${MIN_LENGTH} letters.`;
  else if (places.isError) status = places.error.message;
  else if (places.isFetching || query !== text.trim()) status = "Searching…";
  else if (isSearching && found.length === 0) status = "No match in the 48 connected US states.";

  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Combobox.Root
        items={found}
        filter={null}
        value={value}
        onValueChange={onChange}
        inputValue={text}
        onInputValueChange={setText}
        itemToStringLabel={(place: ChosenPlace) => place.label}
        isItemEqualToValue={(a: ChosenPlace, b: ChosenPlace) => a.at === b.at}
        autoHighlight
      >
        <div className="relative">
          <MapPin className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Combobox.Input
            id={id}
            placeholder="City or address"
            aria-invalid={error !== undefined}
            aria-describedby={error ? `${id}-error` : undefined}
            className="h-10 w-full rounded-lg border border-input bg-card pr-2.5 pl-8.5 text-base outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/40 aria-invalid:border-destructive sm:text-sm"
          />
        </div>
        <Combobox.Portal>
          <Combobox.Positioner sideOffset={4} className="z-50 w-(--anchor-width)">
            <Combobox.Popup className="max-h-64 origin-(--transform-origin) overflow-y-auto rounded-lg bg-card p-1 text-sm shadow-lg ring-1 ring-border transition-[opacity,scale] duration-150 ease-out data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0">
              <Combobox.Status className="px-2 py-1.5 text-muted-foreground empty:hidden">
                {status}
              </Combobox.Status>
              <Combobox.List>
                {(place: ChosenPlace) => (
                  <Combobox.Item
                    key={place.at}
                    value={place}
                    className="cursor-pointer rounded-md px-2 py-2 outline-none select-none data-highlighted:bg-muted"
                  >
                    {place.label}
                  </Combobox.Item>
                )}
              </Combobox.List>
              {found.length > 0 && (
                <p className="px-2 pt-1 text-[0.6875rem] text-muted-foreground">
                  Powered by{" "}
                  <a
                    className="underline"
                    href="https://www.geoapify.com/"
                    target="_blank"
                    rel="noreferrer"
                  >
                    Geoapify
                  </a>
                </p>
              )}
            </Combobox.Popup>
          </Combobox.Positioner>
        </Combobox.Portal>
      </Combobox.Root>
      <FieldError id={id} message={error} />
    </div>
  );
}

export function FieldError({ id, message }: { id: string; message: string | undefined }) {
  if (!message) return null;
  return (
    <p id={`${id}-error`} className="text-sm text-destructive">
      {message}
    </p>
  );
}

function useDebounced(value: string, delay: number): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return settled;
}
