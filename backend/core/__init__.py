"""Shared, framework-agnostic logic for the Nutritional Insights backend.

Everything in this package is plain Python so it can be unit-tested and run by
the local dev server without the Azure Functions host. ``function_app.py``
only wires these functions to Azure triggers.
"""
