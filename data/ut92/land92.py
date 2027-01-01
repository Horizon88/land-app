"""Intersect positive private layers before subtracting independent public layers."""


def subtract(state, trust, sma, other, pad):
    return state.intersection(sma).difference(trust).difference(other).difference(pad)
