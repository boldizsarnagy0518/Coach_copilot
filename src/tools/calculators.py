"""Powerlifting calculator tools with LangChain tool decorators."""

import csv
import math
from pathlib import Path

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field, model_validator

# The coach's chart: percent of 1RM by RPE (rows) and reps (columns).
with Path(__file__).with_name("rpe_chart.csv").open(encoding="utf-8") as file:
    RPE_CHART = {
        (float(row["rpe"]), reps): float(row[str(reps)])
        for row in csv.DictReader(file)
        for reps in range(1, 13)
    }

# A result from the chart is a ready answer in both languages, first English, then Hungarian.
IN_HUNGARIAN = "\nMagyarul: "


class E1RMInput(BaseModel):
    """Input for E1RM calculation."""

    weight: float = Field(description="Weight lifted in kg")
    reps: int = Field(description="Number of repetitions performed")


class IPFGLInput(BaseModel):
    """Input for IPF Goodlift points calculation."""

    total: float = Field(description="Total weight lifted (S+B+D) in kg")
    bodyweight: float = Field(description="Athlete's bodyweight in kg")
    is_male: bool = Field(default=True, description="True for male, False for female")


class PlatesInput(BaseModel):
    """Input for plate loading calculation."""

    target: float = Field(description="Target weight in kg")
    bar: float = Field(default=20.0, description="Bar weight in kg (default 20kg)")


def _e1rm_value(weight: float, reps: int) -> float:
    if weight <= 0:
        raise ValueError("weight must be > 0")
    if reps < 1 or reps > 30:
        raise ValueError("reps must be between 1 and 30")
    if reps == 1:
        return round(weight, 1)
    return round(weight * (1 + reps / 30), 1)


def _ipf_gl_value(total: float, bodyweight: float, is_male: bool) -> float:
    if total <= 0:
        raise ValueError("total must be > 0")
    if bodyweight <= 0:
        raise ValueError("bodyweight must be > 0")

    if is_male:
        coeffs = [1199.72839, 1025.18162, 0.00921]
    else:
        coeffs = [610.32796, 1045.59282, 0.03048]

    denom = coeffs[0] - coeffs[1] * math.exp(-coeffs[2] * bodyweight)
    if denom <= 0:
        raise ValueError("invalid calculation input")
    return round(100 * total / denom, 2)


def _plates_value(target: float, bar: float) -> dict:
    if bar <= 0:
        raise ValueError("bar must be > 0")
    if target < bar:
        raise ValueError("target must be >= bar")

    available = [25, 20, 15, 10, 5, 2.5, 1.25]
    per_side = (target - bar) / 2
    result = {}

    for plate in available:
        count = int(per_side // plate)
        if count > 0:
            result[plate] = count
            per_side -= count * plate

    actual = bar + sum(w * c * 2 for w, c in result.items())
    return {"plates": result, "actual": round(actual, 2)}


@tool(args_schema=E1RMInput)
def calculate_e1rm(weight: float, reps: int) -> str:
    """Calculate estimated 1 rep max using Epley formula. Use when user asks about 1RM or provides weight x reps."""
    try:
        result = _e1rm_value(weight, reps)
        if reps == 1:
            return f"E1RM: {result} kg (actual 1RM)"
        return f"E1RM: {result} kg (Epley formula: {weight} * (1 + {reps}/30))"
    except ValueError as e:
        return f"Error: {e}"


@tool(args_schema=IPFGLInput)
def calculate_ipf_gl(total: float, bodyweight: float, is_male: bool = True) -> str:
    """Calculate IPF Goodlift points. Use when user asks about IPF points or GL score."""
    try:
        points = _ipf_gl_value(total, bodyweight, is_male)
        gender = "male" if is_male else "female"
        return f"IPF GL Points: {points} ({gender}, {total}kg total at {bodyweight}kg BW)"
    except ValueError as e:
        return f"Error: {e}"


@tool(args_schema=PlatesInput)
def calculate_plates(target: float, bar: float = 20.0) -> str:
    """Calculate plates needed per side for a target weight. Use when user asks about plate loading."""
    try:
        data = _plates_value(target, bar)
        if not data["plates"]:
            return f"Per side: no plates. Actual total: {data['actual']}kg (target: {target}kg)"
        plate_str = ", ".join(f"{count}x{plate}kg" for plate, count in data["plates"].items())
        return f"Per side: {plate_str}. Actual total: {data['actual']}kg (target: {target}kg)"
    except ValueError as e:
        return f"Error: {e}"


def e1rm(weight: float, reps: int) -> float:
    """Epley formula: weight * (1 + reps/30)."""
    return _e1rm_value(weight, reps)


def ipf_gl(total: float, bodyweight: float, is_male: bool = True) -> float:
    """IPF Goodlift points."""
    return _ipf_gl_value(total, bodyweight, is_male)


def plates(target: float, bar: float = 20.0) -> dict:
    """Calculate plates per side."""
    return _plates_value(target, bar)


ALL_TOOLS = [calculate_e1rm, calculate_ipf_gl, calculate_plates]


class E1RMWithRPEInput(E1RMInput):
    rpe: float | None = Field(description="RPE of the set, null if the user names none")

    @model_validator(mode="before")
    @classmethod
    def rpe_is_optional(cls, data: dict) -> dict:
        """Optional here, but not in the schema that the model sees: a small model skips optional fields."""
        return {"rpe": None, **data}


class TrainingWeightInput(BaseModel):
    """Input for a training weight from the RPE chart."""

    max_weight: float = Field(description="1 rep max in kg")
    reps: int = Field(description="Planned number of repetitions")
    rpe: float = Field(description="Planned RPE, exactly as the user wrote it")


def _chart_percent(reps: int, rpe: float) -> float:
    if (rpe, reps) not in RPE_CHART:
        raise ValueError(
            f"The RPE chart has no value for {reps} reps at RPE {rpe:g}, so there is no estimate. "
            f"It has only RPE 4 to 10 in steps of 0.5, and 1 to 12 reps.{IN_HUNGARIAN}"
            f"Az RPE-táblázatban nincs érték {reps} ismétlésre RPE {rpe:g} mellett, ezért nincs becslés. "
            "Csak 4 és 10 közötti RPE van benne 0.5-ös lépésekben, és 1-12 ismétlés."
        )
    return RPE_CHART[rpe, reps]


@tool("calculate_e1rm", args_schema=E1RMWithRPEInput)
def calculate_e1rm_with_rpe(weight: float, reps: int, rpe: float | None = None, config: RunnableConfig = None) -> str:
    """Calculate estimated 1 rep max using Epley formula, or the RPE chart if the user names an RPE. Use when user asks about 1RM or provides weight x reps."""
    if rpe is None:
        question = ((config or {}).get("configurable") or {}).get("question", "")
        if "rpe" in question.lower():
            return "Error: the question names an RPE. Call this tool again with weight, reps and rpe."
        return calculate_e1rm.func(weight, reps)
    try:
        if weight <= 0:
            raise ValueError("weight must be > 0")
        percent = _chart_percent(reps, rpe)
        result = round(weight / percent * 100, 1)
        return (
            f"E1RM: {result} kg by the RPE chart ({reps} reps at RPE {rpe:g} is {percent:g}% of 1RM).{IN_HUNGARIAN}"
            f"A becsült 1RM {result} kg az RPE-táblázat szerint ({reps} ismétlés RPE {rpe:g} mellett az 1RM {percent:g}%-a)."
        )
    except ValueError as e:
        return f"Error: {e}"


@tool(args_schema=TrainingWeightInput)
def calculate_training_weight(max_weight: float, reps: int, rpe: float) -> str:
    """Calculate the training weight for planned reps and RPE from a known 1 rep max, with the RPE chart."""
    try:
        if max_weight <= 0:
            raise ValueError("1RM must be > 0")
        percent = _chart_percent(reps, rpe)
        exact = round(max_weight * percent / 100, 2)
        rounded = math.floor(exact / 2.5 + 0.5) * 2.5
        return (
            f"By the RPE chart, {reps} reps at RPE {rpe:g} is {percent:g}% of 1RM. "
            f"Of {max_weight:g} kg this is exactly {exact:g} kg, rounded to 2.5 kg: {rounded:g} kg.{IN_HUNGARIAN}"
            f"Az RPE-táblázat szerint {reps} ismétlés RPE {rpe:g} mellett az 1RM {percent:g}%-a. "
            f"{max_weight:g} kg-nál ez pontosan {exact:g} kg, 2.5 kg-ra kerekítve {rounded:g} kg."
        )
    except ValueError as e:
        return f"Error: {e}"


# Only for chats in which the user wrote "RPE". Here calculate_e1rm replaces the one above.
RPE_CHART_TOOLS = [calculate_e1rm_with_rpe, calculate_training_weight]
