
ALLOWED_EXTENSIONS = {
    ".pdf",
    ".txt",
    ".docx",
    ".xlsx",
    ".pptx",
    ".json",
}

DENIED_EXTENSIONS = {
    ".zip",
    ".exe",
    ".msi",
    ".bat",
    ".cmd",
    ".ps1",
    ".dll",
    ".sqlite",
    ".db",
}

SKIPPED_DIRECTORIES = {
    "qdrant_db",
    "processed",
    "manifests",
}
