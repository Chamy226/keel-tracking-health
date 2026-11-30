# Keel PRD

## Problem

A small team adds analytics. A later release drops `amount`, changes it from a number to a string, invents an event that was never defined, or sends an email address in the payload. The dashboard still loads. Decisions made from it are wrong, and someone notices weeks later by hand.

## User

An indie developer, or a product team of a few people, who owns a short event dictionary and wants to know what broke before they present a chart.

## MVP

A local file in and an HTML report out.

- Input: `data/dictionary.yaml` and `data/events.jsonl`
- Output: a health score from 100, and the list of breaks

The mock batch ships with five planted breaks. A score of 50 on that file means the pipeline saw each break once.

## Out of scope

Hosting, login, tag managers, session replay, billing, n8n, and a live Databricks workspace. Those wait until this local report is worth reading on a real export.
