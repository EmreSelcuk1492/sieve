// The core of Sieve: a type-safe PII extraction function.
//
// The LLM does ONLY the fuzzy part — finding PII. Everything exact and
// reversible (replacing, mapping, restoring) is plain Python in app/scrub.py.

enum PIIType {
  NAME
  EMAIL
  PHONE
  SSN
  ADDRESS
  DATE_OF_BIRTH
  CREDIT_CARD
  OTHER
}

class PIIItem {
  // Stable per-item index so placeholders read as [EMAIL_2], [NAME_1], etc.
  index int
  type PIIType
  // The exact substring as it appears in the document, so Python can find and
  // replace it verbatim. @check (non-blocking) flags emails that don't look
  // like emails without throwing — surfaced to the caller for inspection.
  value string @check(plausible_email, {{
    this.type != "EMAIL" or this|regex_match("[^@\\s]+@[^@\\s]+\\.[^@\\s]+")
  }})
}

class PIIExtraction {
  items PIIItem[]
  containsSensitivePII bool @description("True if any SSN, credit card, financial, or health data is present")
}

function ExtractPII(document: string) -> PIIExtraction {
  client SecureLocalLLM        // privacy by default. Swap to CloudLLM to compare — that's the one-line change.
  prompt #"
    Extract all personally identifiable information (PII) from the document.
    Look for: names, email addresses, phone numbers, postal addresses,
    social security numbers, credit card numbers, dates of birth, and any
    other personal data.

    Rules:
    - Copy each value EXACTLY as it appears in the document (verbatim substring).
    - Give each item a 1-based index, counting up across all items.
    - Set containsSensitivePII to true if any SSN, credit card, or health data appears.

    {{ ctx.output_format }}

    {{ _.role("user") }}
    {{ document }}
  "#
}

// --- In-IDE eval loop -------------------------------------------------------
// Run these in the BAML playground / VSCode extension to test the prompt
// WITHOUT running the whole app.

test BasicPII {
  functions [ExtractPII]
  args {
    document #"
      John Doe was born 01/02/1980. Email john.doe@email.com,
      phone 555-123-4567. Lives at 123 Main St, Springfield, IL 62704.
    "#
  }
}

test SensitivePII {
  functions [ExtractPII]
  args {
    document #"
      Patient Maria Garcia, SSN 123-45-6789, paid with card 4111 1111 1111 1111.
    "#
  }
}

test NoPII {
  functions [ExtractPII]
  args { document "This document contains no personal information." }
}

test SneakyPII {
  functions [ExtractPII]
  args {
    document #"
      reach me — j dot smith at gmail dot com — or five five five, two one two, oh oh oh oh.
    "#
  }
}
