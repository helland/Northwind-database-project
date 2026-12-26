"""
Service layer for Northwind data queries.

Encapsulates complex ORM queries so views stay thin.  Every public function
returns plain data (querysets, dicts, lists), with no HTTP concerns.
"""
