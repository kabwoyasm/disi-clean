import io
import json
import re
import pandas as pd
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

def clean_numeric_string(value):
    if value is None:
        return None

    val_str = str(value).strip()
    
    if (
        val_str == ""
        or val_str == "--"
        or "NOT_FOUND" in val_str
        or val_str.lower() == "null"
    ):
        return None

    try:
        val_str = re.sub(r"(/[=-])", "", val_str)
        val_str = val_str.replace(",", "")
        val_str = val_str.replace("=", "")
        return int(float(val_str))
    except Exception:
        return None


def clean_date_to_dmy(raw_date):
    if not raw_date:
        return None

    cleaned_raw_date = str(raw_date).strip()
    if cleaned_raw_date == "" or cleaned_raw_date.lower() == "null":
        return None

    cleaned_raw_date = cleaned_raw_date.replace(".", "/")

    for fmt in ("%d/%m/%y", "%d/%m/%Y", "%d-%m-%y", "%d-%m-%Y"):
        try:
            parsed_date = pd.to_datetime(cleaned_raw_date, format=fmt, errors="raise")
            if not pd.isna(parsed_date):
                return parsed_date.strftime("%d-%m-%Y")
        except (ValueError, TypeError):
            continue

    try:
        parsed_date = pd.to_datetime(cleaned_raw_date, errors="coerce")
        if not pd.isna(parsed_date):
            return parsed_date.strftime("%d-%m-%Y")
    except Exception:
        pass

    return None


def clean_all_schemas(raw_text):
    if pd.isna(raw_text) or not str(raw_text).strip():
        return None

    try:
        raw_str = str(raw_text).strip()
        
        # Safe preprocessing for broken JSON missing properties
        fixed_text = re.sub(r':\s*,', ': null,', raw_str)
        
        loaded_data = json.loads(fixed_text)
        data = {str(k).upper(): v for k, v in loaded_data.items()}

        form_type = str(data.get("FORM_TYPE", "")).upper()
        doc_type = str(data.get("DOCUMENT_TYPE", "")).upper()

        # Fuzzy validation matches
        is_sf24 = (
            "TABLE_ROWS" in data 
            or "STANDARD CONTRIBUTIONS" in form_type 
            or "SF24" in doc_type 
            or "SF24" in form_type
        )
        is_sf50 = ("SF50" in form_type or "SF50" in doc_type)

        # =====================================================================
        # SF24 / STANDARD CONTRIBUTIONS RETURN FORM
        # =====================================================================
        if is_sf24:
            raw_date = data.get("DATE_OF_SUBMISSION")
            if raw_date:
                data["DATE_OF_SUBMISSION"] = clean_date_to_dmy(raw_date)

            raw_receipt = data.get("RECEIPT_DATE")
            if raw_receipt:
                data["RECEIPT_DATE"] = clean_date_to_dmy(raw_receipt)

            numeric_fields = [
                "NO_OF_ENTRIES",
                "TOTAL_VALUE_SHILLINGS",
                "STANDARD_CONTRIBUTIONS_TOTAL",
                "GRAND_TOTAL",
            ]
            for field in numeric_fields:
                if field in data:
                    data[field] = clean_numeric_string(data[field])

            if data.get("EMPLOYER_NUMBER") == "":
                data["EMPLOYER_NUMBER"] = None

            if "TABLE_ROWS" in data and isinstance(data["TABLE_ROWS"], list):
                for row in data["TABLE_ROWS"]:
                    row_upper = {str(rk).upper(): rv for rk, rv in row.items()}
                    row_upper["AMOUNT"] = clean_numeric_string(row_upper.get("AMOUNT"))
                    if row_upper.get("REMARKS") == "":
                        row_upper["REMARKS"] = None
                    
                    membership_num = row_upper.get("FUND_MEMBERSHIP_NUMBER") or row_upper.get("MEMBER_NUMBER")
                    if membership_num is not None:
                        row_upper["FUND_MEMBERSHIP_NUMBER"] = str(membership_num).replace(".", "").strip()
                    
                    row.clear()
                    row.update(row_upper)
            return data

        # =====================================================================
        # SF50
        # =====================================================================
        elif is_sf50:
            submission_date = None
            raw_date = data.get("RECEIPT_DATE") or data.get("DATE_OF_SIGNATURE") or data.get("DATE_OF_SUBMISSION")
            if raw_date:
                submission_date = clean_date_to_dmy(raw_date)

            raw_year = data.get("CONTRIBUTION_YEAR") or data.get("YEAR")
            full_year = (
                f"19{str(raw_year).strip()}"
                if raw_year and len(str(raw_year).strip()) == 2
                else raw_year
            )

            amount_paid_shs = clean_numeric_string(data.get("AMOUNT_PAID_SHS"))
            amount_paid_cts = clean_numeric_string(data.get("AMOUNT_PAID_CTS"))
            fines_shs = clean_numeric_string(data.get("FINES_AND_PENALTIES_SHS"))
            fines_cts = clean_numeric_string(data.get("FINES_AND_PENALTIES_CTS"))
            special_shs = clean_numeric_string(data.get("SPECIAL_CONTRIBUTIONS_SHS"))
            special_cts = clean_numeric_string(data.get("SPECIAL_CONTRIBUTIONS_CTS"))
            std_shs = clean_numeric_string(data.get("STANDARD_CONTRIBUTIONS_SHS"))
            std_cts = clean_numeric_string(data.get("STANDARD_CONTRIBUTIONS_CTS"))
            total_due_shs = clean_numeric_string(data.get("TOTAL_DUE_SHS")) or clean_numeric_string(data.get("TOTAL_VALUE_SHILLINGS"))
            total_due_cts = clean_numeric_string(data.get("TOTAL_DUE_CTS"))
            receipt_amount = clean_numeric_string(data.get("RECEIPT_AMOUNT")) or clean_numeric_string(data.get("GRAND_TOTAL"))

            receipt_emp_num = data.get("RECEIPT_EMPLOYER_NUMBER") or data.get("EMPLOYER_NUMBER")
            if receipt_emp_num is not None:
                try:
                    receipt_emp_num = int(str(receipt_emp_num).replace(" ", ""))
                except Exception:
                    pass

            return {
                "FORM_TYPE": "SF50",
                "EMPLOYER_NAME": data.get("EMPLOYER_NAME"),
                "EMPLOYER_NUMBER": data.get("EMPLOYER_REGISTRATION_NUMBER") or data.get("EMPLOYER_NUMBER"),
                "ADDRESS": data.get("EMPLOYER_ADDRESS") or data.get("ADDRESS"),
                "BATCH_NUMBER": data.get("RECEIPT_BATCH_NUMBER") or data.get("BATCH_NUMBER"),
                "NO_OF_ENTRIES": "0",
                "TOTAL_VALUE_SHILLINGS": total_due_shs,
                "SERIAL_NUMBER_FORM": data.get("RECEIPT_NUMBER") or data.get("SERIAL_NUMBER_FORM"),
                "MONTH": data.get("CONTRIBUTION_MONTH") or data.get("MONTH"),
                "YEAR": full_year,
                "CHEQUE_NUMBER": data.get("CHEQUE_NUMBER"),
                "DATE_OF_SUBMISSION": submission_date,
                "AMOUNT_PAID_SHS": amount_paid_shs,
                "AMOUNT_PAID_CTS": amount_paid_cts,
                "RECEIPT_AMOUNT": receipt_amount,
                "RECEIPT_DATE": submission_date,
                "RECEIPT_EMPLOYER_NUMBER": receipt_emp_num,
                "LESS_ADJUSTMENTS_SHS": clean_numeric_string(data.get("LESS_ADJUSTMENTS_SHS")),
                "STANDARD_CONTRIBUTIONS_SHS": std_shs,
                "STANDARD_CONTRIBUTIONS_TXT": std_cts,
                "SPECIAL_CONTRIBUTIONS_SHS": special_shs,
                "SPECIAL_CONTRIBUTIONS_CTS": special_cts,
                "FINES_AND_PENALTIES_SHS": fines_shs,
                "FINES_AND_PENALTIES_CTS": fines_cts,
                "TOTAL_DUE_SHS": total_due_shs,
                "TOTAL_DUE_CTS": total_due_cts,
                "TABLE_ROWS": [],
            }

        # =====================================================================
        # SS09 / SF09 / ANY OTHER FALLBACK MATCHES
        # =====================================================================
        else:
            table_rows = []
            amt1 = clean_numeric_string(data.get("CONTRIBUTION_AMOUNT_1"))
            amt2 = clean_numeric_string(data.get("CONTRIBUTION_AMOUNT_2"))

            form_label = "SF09" if (
                "SS09" in doc_type or "SF09" in doc_type 
                or "SS09" in form_type or "SF09" in form_type 
                or "EXTRACTION_ID" in data
            ) else "SF09" # Force processing under your structural layout rather than flagging EMPTY

            member_name = data.get("MEMBER_NAME") or data.get("EMPLOYEE_NAME")
            member_num = data.get("MEMBER_NUMBER") or data.get("FUND_MEMBERSHIP_NUMBER") or data.get("MEMBER_NO")

            if amt1 is not None:
                table_rows.append({
                    "AMOUNT": amt1,
                    "EMPLOYEE_NAME": member_name,
                    "FUND_MEMBERSHIP_NUMBER": member_num,
                    "PERSONAL_NUMBER": "01",
                    "REMARKS": None,
                })
            if amt2 is not None:
                table_rows.append({
                    "AMOUNT": amt2,
                    "EMPLOYEE_NAME": member_name,
                    "FUND_MEMBERSHIP_NUMBER": member_num,
                    "PERSONAL_NUMBER": "02",
                    "REMARKS": None,
                })

            fallback_year = data.get("CONTRIBUTION_YEAR_2") or data.get("CONTRIBUTION_YEAR_1") or data.get("YEAR")
            full_year = (
                f"19{str(fallback_year).strip()}"
                if fallback_year and len(str(fallback_year).strip()) == 2
                else fallback_year
            )
            
            grand_total = sum(r["AMOUNT"] for r in table_rows) if table_rows else clean_numeric_string(data.get("GRAND_TOTAL")) or clean_numeric_string(data.get("TOTAL_VALUE_SHILLINGS"))

            raw_date = (
                data.get("DATE_OF_SUBMISSION") 
                or data.get("RECEIPT_DATE") 
                or data.get("DATE_OF_SIGNATURE")
            )
            submission_date = clean_date_to_dmy(raw_date)

            return {
                "FORM_TYPE": form_label,
                "EMPLOYER_NAME": data.get("EMPLOYER_NAME"),
                "EMPLOYER_NUMBER": data.get("EMPLOYER_NUMBER") or data.get("EMPLOYER_REGISTRATION_NUMBER"),
                "ADDRESS": data.get("ADDRESS") or data.get("EMPLOYER_ADDRESS"),
                "BATCH_NUMBER": data.get("BATCH_NUMBER") or data.get("RECEIPT_BATCH_NUMBER"),
                "NO_OF_ENTRIES": str(len(table_rows)) if table_rows else data.get("NO_OF_ENTRIES"),
                "TOTAL_VALUE_SHILLINGS": grand_total,
                "SERIAL_NUMBER_FORM": data.get("SERIAL_NUMBER_FORM") or data.get("RECEIPT_NUMBER"),
                "MONTH": data.get("MONTH"),
                "YEAR": full_year,
                "CHEQUE_NUMBER": data.get("CHEQUE_NUMBER"),
                "DATE_OF_SUBMISSION": submission_date,
                "STANDARD_CONTRIBUTIONS_TOTAL": grand_total,
                "SPECIAL_CONTRIBUTIONS_PENALTIES": data.get("SPECIAL_CONTRIBUTIONS_PENALTIES"),
                "GRAND_TOTAL": grand_total,
                "TABLE_ROWS": table_rows,
            }

    except Exception:
        return None

# =====================================================================
# FASTAPI ENDPOINT
# =====================================================================

@app.post("/clean")
async def clean_csv_endpoint(file: UploadFile = File(...)):
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload a standard CSV file.")

    contents = await file.read()
    
    try:
        df = pd.read_csv(io.BytesIO(contents))
        
        if "extracted_data" not in df.columns:
            raise HTTPException(status_code=400, detail="Missing required column 'extracted_data' in CSV.")

        df["cleaned_json"] = df["extracted_data"].apply(clean_all_schemas)
        
        temp_dicts = df["cleaned_json"].apply(lambda x: x if isinstance(x, dict) else {})
        df_cleaned_cols = pd.json_normalize(temp_dicts)
        
        if df_cleaned_cols.empty:
            raise HTTPException(status_code=422, detail="Extraction produced zero valid structured records from data.")

        if "TABLE_ROWS" in df_cleaned_cols.columns:
            df_cleaned_cols["TABLE_ROWS"] = df_cleaned_cols["TABLE_ROWS"].apply(
                lambda x: json.dumps(x) if isinstance(x, list) else None
            )

        csv_buffer = io.StringIO()
        df_cleaned_cols.to_csv(csv_buffer, index=False)
        csv_buffer.seek(0)

        output_filename = f"cleaned_{file.filename}"

        return StreamingResponse(
            io.BytesIO(csv_buffer.getvalue().encode("utf-8")),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={output_filename}"}
        )

    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"An error occurred while processing the file: {str(e)}")