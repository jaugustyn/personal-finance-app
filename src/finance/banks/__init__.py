"""One module per bank. To add a bank, write a module and add it to PARSERS.

A module has NAME, the HEADERS that identify its files, and parse(row). It only
reads data: it never uses the database.
"""
from finance.banks import credit_agricole, revolut

PARSERS = (credit_agricole, revolut)
