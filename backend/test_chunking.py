from app.ingest.chunking import chunk_text, chunk_pages

# Exactly 500 characters: one chunk
result = chunk_text("a" * 500)
assert len(result) == 1
assert result[0][0] == 0
assert result[0][1] == 500

# 501 characters: two chunks
result = chunk_text("a" * 501)
assert len(result) == 2
assert result[0][0] == 0
assert result[1][0] == 400
assert result[1][1] == 501

# Empty text: no chunks
assert chunk_text("") == []

# Page-level indexes start at zero
result = chunk_pages([(1, "a" * 501), (2, "b" * 10)])
assert result[0]["chunk_index"] == 0
assert result[1]["chunk_index"] == 1
assert result[2]["page_number"] == 2
assert result[2]["chunk_index"] == 0

print("All chunking tests passed.")