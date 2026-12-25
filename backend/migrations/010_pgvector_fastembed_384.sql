-- Migration 010: pgvector vector(384) column type for context_chunks (Spec 05V A1)
CREATE EXTENSION IF NOT EXISTS vector;

-- Alter context_chunks.embedding from FLOAT8[] to vector(384)
ALTER TABLE context_chunks 
    ALTER COLUMN embedding TYPE vector(384) 
    USING embedding::real[]::vector(384);
