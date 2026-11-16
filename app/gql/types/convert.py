import dataclasses

import strawberry


def model_to_type(type_cls, obj, **overrides):
    """Kopiuje pola typu strawberry (dataclass) z modelu ORM o tych samych nazwach atrybutów.

    overrides: pola podane ręcznie, np. zagnieżdżone typy, których nie da się skopiować wprost.
    """
    return type_cls(
        **{
            f.name: overrides[f.name] if f.name in overrides else getattr(obj, f.name)
            for f in dataclasses.fields(type_cls)
        }
    )


def apply_input(obj, data) -> None:
    """Przepisuje na model tylko pola wysłane w inpucie (UNSET = pomiń, None = wyczyść)."""
    for field, value in vars(data).items():
        if value is not strawberry.UNSET:
            setattr(obj, field, value)
