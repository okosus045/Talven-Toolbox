Artificial counters for offline demonstration only. They are not measurements. Run:

```sh
python -m netbudget analyze examples/manual.synthetic.csv --counter-bits 32
```

The report distinguishes a possible wrap, another counter decrease/reset, interface identity change, and valid observed intervals. Possible wrap and reset intervals are excluded from totals.
