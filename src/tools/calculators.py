"""Powerlifting calculator tools with LangChain tool decorators."""

import math

from langchain_core.tools import tool
from pydantic import BaseModel, Field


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
