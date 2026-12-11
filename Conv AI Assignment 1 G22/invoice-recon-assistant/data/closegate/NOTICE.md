# Closegate data

Converted from the closegate Reconciliation & Policy-Gate Benchmark, `seed/` folder (neullabs/closegate-recon-bench on Hugging Face), licensed Apache-2.0. The source states that all data is synthetic. Converted by `scripts/import_closegate.py`; see that file for the mapping rules. The original files are kept unchanged in `source/`.

Licence: Apache License 2.0, https://www.apache.org/licenses/LICENSE-2.0 . Changes made: converted to CSV, re-numbered (see id_map.csv), invoice numbers added in front of matching GL references, due dates added (SL date + 30 days).

Run the assistant on it:

```bash
RECON_DATA_DIR=data/closegate RECON_TODAY=2025-04-30 RECON_AMOUNT_TOLERANCE=5 streamlit run app.py
```
