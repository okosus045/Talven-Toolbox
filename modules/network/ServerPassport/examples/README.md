These two JSON files are entirely synthetic demonstration snapshots. Their domain names, IP values, certificate hashes and SSH fingerprints are not real paired observations, and must never be treated as trusted fingerprints or as destinations to probe. Use only `compare` (an offline operation) to demonstrate the report:

```sh
python -m serverpassport compare examples/before.synthetic.json examples/after.synthetic.json --lang en
```
