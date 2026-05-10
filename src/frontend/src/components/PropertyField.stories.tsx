import * as React from "react";

import {
  PropertyField,
  type Property,
  type PropertyValue,
} from "./PropertyField";

const meta = {
  title: "Components/PropertyField",
  component: PropertyField,
  parameters: {
    layout: "centered",
  },
};

export default meta;

function StatefulPropertyField<T extends PropertyValue>({
  label,
  initialProperty,
  unit,
  editable = true,
}: {
  label: string;
  initialProperty: Property<T>;
  unit?: string;
  editable?: boolean;
}) {
  const [property, setProperty] = React.useState<Property<T>>(initialProperty);

  const handleChange = React.useCallback((value: T) => {
    setProperty((current) => ({
      ...current,
      value,
      status: "confirmed",
      source: "user",
      confidence: 1,
      last_modified: new Date(),
    }));
  }, []);

  return (
    <div className="w-[28rem] rounded-md border border-border bg-background p-4">
      {editable ? (
        <PropertyField
          label={label}
          property={property}
          unit={unit}
          editable
          onChange={handleChange}
        />
      ) : (
        <PropertyField label={label} property={property} unit={unit} />
      )}
    </div>
  );
}

export function Confirmed() {
  return (
    <StatefulPropertyField
      label="Thickness"
      unit="mm"
      initialProperty={{
        value: 100,
        status: "confirmed",
        source: "type_catalog",
        confidence: 1,
        modified_by: "system",
      }}
    />
  );
}

export function Default() {
  return (
    <StatefulPropertyField
      label="Fire rating"
      unit="min"
      initialProperty={{
        value: 60,
        status: "default",
        source: "system_default",
        confidence: 0.72,
        modified_by: "system",
      }}
    />
  );
}

export function Unknown() {
  return (
    <StatefulPropertyField
      label="Material"
      initialProperty={{
        value: "Unknown",
        status: "unknown",
        source: "user",
        confidence: 0,
        modified_by: "owner",
      }}
    />
  );
}

export function EngineerOnly() {
  return (
    <StatefulPropertyField
      label="Load bearing"
      editable={false}
      initialProperty={{
        value: false,
        status: "engineer_only",
        source: "engineer",
        confidence: 1,
        modified_by: "engineer",
      }}
    />
  );
}

export function Calculated() {
  return (
    <StatefulPropertyField
      label="Area"
      unit="sqm"
      editable={false}
      initialProperty={{
        value: 18.5,
        status: "calculated",
        source: "calculation",
        confidence: 1,
        modified_by: "system",
      }}
    />
  );
}
