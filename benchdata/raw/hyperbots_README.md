---
license: cc-by-4.0
language:
  - en
pretty_name: Synthetic Invoice Extraction (HyperAPI eval set)
size_categories:
  - n<1K
task_categories:
  - text-generation
tags:
  - invoice
  - enterprise-documents
  - key-information-extraction
  - document-ai
  - ocr
  - finance
  - synthetic
  - hyperapi
configs:
  - config_name: default
    data_files:
      - split: test
        path: data/test.jsonl
---

# Synthetic Invoice Extraction

A fully synthetic set of **200 invoices** for testing key-information and line-item extraction. Each invoice comes in three forms: a rendered **HTML** document, an **OCR-style plain-text** version that keeps the layout, and **gold labels** in the same shape as the output of [HyperAPI](https://apis.hyperbots.com?utm_source=huggingface&utm_medium=dataset_card&utm_campaign=hyperapi_hf&utm_content=synthetic-invoice-extraction)'s `POST /v1/extract`.

It was built by [Hyperbots](https://www.hyperbots.com?utm_source=huggingface&utm_medium=dataset_card&utm_campaign=hyperapi_hf&utm_content=synthetic-invoice-extraction) so developers can benchmark [HyperAPI](https://huggingface.co/spaces/hyperbots-inc/HyperAPI), or any other extraction pipeline, on data they're free to share, without exposing real financial documents. It is one of the datasets in the **Hyperbots synthetic document suite**, which also covers 31 enterprise document types, parsing, classification, splitting, PII redaction, handwriting, stamps, bad scans and dense pages (see the table below).

> **All data is synthetic.** Every company, person, address, invoice number and amount was generated at random by `generate.js`. Any resemblance to a real business is coincidental.


> **Benchmarking a document AI vendor?** Score [HyperAPI](https://huggingface.co/spaces/hyperbots-inc/HyperAPI) on this dataset with a [free API key](https://apis.hyperbots.com/dashboard/register?utm_source=huggingface&utm_medium=dataset_card&utm_campaign=hyperapi_hf&utm_content=synthetic-invoice-extraction) (30 pages a month), try it with no code in the [live demo](https://huggingface.co/spaces/nchhaya/hyperapi-demo), or [request a proof of concept](https://www.hyperbots.com/request-demo?utm_source=huggingface&utm_medium=dataset_card&utm_campaign=hyperapi_hf&utm_content=synthetic-invoice-extraction) on your own documents.

## What makes it non-trivial

| Variation | Values |
|---|---|
| Layouts | `classic`, `modern`, `compact`, `two-column` (header split into two columns), `ledger` (up to 12 line items) |
| Countries / currencies | US (USD), UK (GBP), India (INR), Canada (CAD), Australia (AUD), Germany and France (EUR) |
| Date formats | `MM/DD/YYYY`, `DD/MM/YYYY`, `Mon D, YYYY`, `D Month YYYY`, ISO. Gold labels are always ISO `YYYY-MM-DD` |
| Field labels | e.g. "Invoice No." / "Invoice #" / "Bill No."; "Total" / "Amount Due" / "Balance Due" / "Grand Total" |
| Tax | Sales Tax, VAT, GST or GST/HST at country-appropriate rates, including 0% |
| Parties | Both vendor and bill-to blocks, so models have to pick the right company name |

Every row is arithmetically consistent: the line totals add up to the subtotal, and the subtotal plus tax equals the total.

## Schema

| Column | Type | Description |
|---|---|---|
| `id` | string | `syn-inv-0001` … `syn-inv-0200` |
| `layout` | string | Layout template |
| `country` | string | Vendor country code |
| `date_format` | string | `us`, `eu`, `iso`, `short`, `long` |
| `num_line_items` | int | Number of line items |
| `ocr_text` | string | Plain text in reading order, the way an OCR engine would return it |
| `html` | string | Self-contained HTML rendering of the invoice (render to PDF or PNG for vision models) |
| `labels.entities` | object | `invoice_number`, `date`, `due_date`, `vendor_name`, `vendor_address`, `bill_to_name`, `bill_to_address`, `po_number`, `payment_terms`, `currency`, `subtotal`, `tax_rate`, `tax_amount`, `total_amount` |
| `labels.line_items` | list | `description`, `quantity`, `unit_price`, `total` |

Amounts are strings formatted like HyperAPI's output (e.g. `"1,250.00"`), and currency is an ISO 4217 code.

```python
from datasets import load_dataset
ds = load_dataset("hyperbots-inc/synthetic-invoice-extraction", split="test")
print(ds[0]["ocr_text"])
print(ds[0]["labels"]["entities"]["total_amount"])
```

## Benchmark HyperAPI in a few minutes

`evaluate_hyperapi.py` uploads each invoice to HyperAPI's Extract endpoint and scores the six core fields (`invoice_number`, `date`, `due_date`, `vendor_name`, `total_amount`, `currency`) plus line-item recall.

```bash
# install the HyperAPI SDK: https://apis.hyperbots.com/docs/quickstart
export HYPERAPI_KEY=hk_test_...      # free key, 30 pages/month: https://apis.hyperbots.com/dashboard/api-keys
python evaluate_hyperapi.py --limit 25          # sends the OCR text as .txt uploads
python evaluate_hyperapi.py --limit 25 --pdf    # renders the HTML to PDF first (pip install weasyprint)
python evaluate_hyperapi.py --dry-run           # checks the scorer with gold labels, no API calls
```

## Regenerating or extending

`generate.js` is deterministic. The same seed always produces byte-identical output.

```bash
node generate.js > data/test.jsonl   # seed 20251113, 200 rows
```

Change the seed or row count at the bottom of the file to create a bigger training set or a fresh held-out set.

## Background

The approach follows Hyperbots' **DocuLite** research. DocuLite generates layout-preserving synthetic invoice text (InvoicePy) and HTML invoice templates (TemplatePy) so LLMs and VLMs can be adapted to invoice extraction without human-annotated data. The work was accepted at the 4th Deployable AI Workshop at AAAI 2026. [Read the summary](https://www.hyperbots.com/research/breaking-the-annotation-barrier-with-doculite?utm_source=huggingface&utm_medium=dataset_card&utm_campaign=hyperapi_hf&utm_content=synthetic-invoice-extraction).

This dataset is a small, public, illustrative set in that spirit. It is **not** the DocuLite training data and not the private Challenging Invoice Extraction dataset.

## Limitations

- The data is clean and English-only. There are no scan artifacts, handwriting, stamps or skew. Render the HTML and add noise if you want to test robustness.
- Product names and address formats come from small lists and are less varied than real-world data.
- Line items are always in a single table with four columns.

## Part of the Hyperbots synthetic document suite

| Dataset | Focus |
|---|---|
| [synthetic-enterprise-doc-extraction](https://huggingface.co/datasets/hyperbots-inc/synthetic-enterprise-doc-extraction) | Field extraction across 31 enterprise document types |
| [synthetic-doc-parsing](https://huggingface.co/datasets/hyperbots-inc/synthetic-doc-parsing) | Layout blocks, reading order, Markdown and tables |
| [synthetic-pii-redaction](https://huggingface.co/datasets/hyperbots-inc/synthetic-pii-redaction) | PII spans and boxes for masking and de-identification |
| [synthetic-doc-classification](https://huggingface.co/datasets/hyperbots-inc/synthetic-doc-classification) | 31-class document classification |
| [synthetic-doc-splitting](https://huggingface.co/datasets/hyperbots-inc/synthetic-doc-splitting) | Multi-document bundles with true boundaries |
| [synthetic-handwritten-forms](https://huggingface.co/datasets/hyperbots-inc/synthetic-handwritten-forms) | Forms filled in handwriting-style script |
| [synthetic-stamped-documents](https://huggingface.co/datasets/hyperbots-inc/synthetic-stamped-documents) | Stamps and seals over printed text |
| [synthetic-bad-scans](https://huggingface.co/datasets/hyperbots-inc/synthetic-bad-scans) | Skew, blur, noise, shadows and compression at 3 severities |
| [synthetic-dense-documents](https://huggingface.co/datasets/hyperbots-inc/synthetic-dense-documents) | Small type, multi-column layouts and long tables |
| **synthetic-invoice-extraction** (this dataset) | Invoice fields and line items (text + HTML) |
| [synthetic-rotated-text](https://huggingface.co/datasets/hyperbots-inc/synthetic-rotated-text) | Pages scanned sideways or upside down, vertical margin text, angled stamps |
| [synthetic-logo-vendor-names](https://huggingface.co/datasets/hyperbots-inc/synthetic-logo-vendor-names) | Vendor names that appear only inside a logo |
| [synthetic-fine-print](https://huggingface.co/datasets/hyperbots-inc/synthetic-fine-print) | Terms and conditions in 4–6 pt type, with clause spans and questions |
| [synthetic-invoice-totals](https://huggingface.co/datasets/hyperbots-inc/synthetic-invoice-totals) | Subtotal, tax, total, payments and balance due side by side with look-alike labels |
| [synthetic-table-gridlines](https://huggingface.co/datasets/hyperbots-inc/synthetic-table-gridlines) | Table text struck through or cut by misaligned grid lines |
| [synthetic-fax-forms](https://huggingface.co/datasets/hyperbots-inc/synthetic-fax-forms) | Faxed forms: skew, 1-bit noise, filled checkboxes and initials over printed text |
| [synthetic-cross-page-tables](https://huggingface.co/datasets/hyperbots-inc/synthetic-cross-page-tables) | Tables that continue across pages, and look-alike tables that must not be joined |
| [synthetic-hindi-business-documents](https://huggingface.co/datasets/hyperbots-inc/synthetic-hindi-business-documents) | Indian business documents in Hindi: GST invoices, bills, lakh/crore amounts, carbon copies and photocopies |
| [synthetic-varied-templates](https://huggingface.co/datasets/hyperbots-inc/synthetic-varied-templates) | 100 unique layouts, each clean and with one failure applied, to measure failures with layout held fixed |
| [synthetic-quality-ladder](https://huggingface.co/datasets/hyperbots-inc/synthetic-quality-ladder) | 25 layouts damaged along four axes (blur, noise, JPEG, resolution) at five levels each, to find where each model stops reading |
| [synthetic-document-packets](https://huggingface.co/datasets/hyperbots-inc/synthetic-document-packets) | 100 multi-document packets as page images, with shared names and the hard cases of page-stream splitting |
| [synthetic-confusable-doc-types](https://huggingface.co/datasets/hyperbots-inc/synthetic-confusable-doc-types) | 20 look-alike document types in 7 groups, with exact, generic or missing titles |

## License and citation

CC BY 4.0. If you use the dataset, please cite:

```bibtex
@misc{hyperbots2026syntheticinvoices,
  title  = {Synthetic Invoice Extraction: an evaluation set for HyperAPI},
  author = {Hyperbots Inc.},
  year   = {2026},
  url    = {https://huggingface.co/datasets/hyperbots-inc/synthetic-invoice-extraction}
}
```

**Links:** [HyperAPI](https://apis.hyperbots.com?utm_source=huggingface&utm_medium=dataset_card&utm_campaign=hyperapi_hf&utm_content=synthetic-invoice-extraction) · [Docs](https://apis.hyperbots.com/docs?utm_source=huggingface&utm_medium=dataset_card&utm_campaign=hyperapi_hf&utm_content=synthetic-invoice-extraction) · [HyperAPI Space](https://huggingface.co/spaces/hyperbots-inc/HyperAPI) · [Python SDK](https://pypi.org/project/hyperapi-sdk/) (`pip install hyperapi-sdk`) · [Hyperbots](https://www.hyperbots.com?utm_source=huggingface&utm_medium=dataset_card&utm_campaign=hyperapi_hf&utm_content=synthetic-invoice-extraction)
