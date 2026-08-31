"""The structured shape an LLM is asked to return.

Reusing `SearchFilters` for the `set` and `add` slots means the JSON schema sent
to the model is generated from the same definition the search layer validates
against -- there is no second field list to keep in sync.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.domain.filters import FilterUpdate, SearchFilters


def _is_list_field(name: str) -> bool:
    annotation = SearchFilters.model_fields[name].annotation
    return getattr(annotation, "__origin__", None) is list


class LlmFilterDelta(BaseModel):
    """What one turn changes, as emitted by a model."""

    model_config = ConfigDict(extra="forbid")

    set: SearchFilters = Field(
        default_factory=SearchFilters,
        description="Criteria to overwrite. Only include fields this message states.",
    )
    add: SearchFilters = Field(
        default_factory=SearchFilters,
        description="Values to add to existing criteria, for 'also' or 'include X too'.",
    )
    remove: list[str] = Field(
        default_factory=list,
        description="Criteria to clear, e.g. 'price', 'mileage', 'year', 'make'.",
    )
    reset: bool = Field(default=False, description="True only if starting a brand new search.")

    def to_update(self) -> FilterUpdate:
        set_values = {name: getattr(self.set, name) for name in self.set.active_fields()}
        add_values: dict[str, list[object]] = {}
        for name in self.add.active_fields():
            value = getattr(self.add, name)
            if _is_list_field(name):
                add_values[name] = list(value)
            else:
                set_values.setdefault(name, value)
        return FilterUpdate(
            set_values=set_values,
            add_values=add_values,
            remove_fields=self.remove,
            reset=self.reset,
        )
