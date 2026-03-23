import json
import re

# 直接复用你主文件里的 chain
from Langchain_chatbi_toolcall import sql_chain, clean_sql, _doris_client


# =========================================================
# 评估函数
# =========================================================

def extract_tables(sql: str) -> set:
    """从SQL里提取用到的表名（传入大写SQL）"""
    pattern = r'FROM\s+(\w+)|JOIN\s+(\w+)'
    matches = re.findall(pattern, sql.upper())
    return {m[0] or m[1] for m in matches}


def extract_fields(sql: str) -> set:
    """从SQL里提取用到的字段名（传入大写SQL）"""
    pattern = r'\b([A-Z_]{3,})\b'
    keywords = {'SELECT', 'FROM', 'WHERE', 'GROUP', 'BY', 'ORDER',
                'COUNT', 'DATE', 'AND', 'OR', 'AS', 'NULL', 'NOT',
                'HAVING', 'LIMIT', 'DISTINCT', 'FORMAT'}
    matches = re.findall(pattern, sql.upper())
    return {m for m in matches if m not in keywords}


def evaluate_single(case: dict, schema: str) -> dict:
    """评估单条测试用例"""

    question        = case["question"]
    expected_sql    = case["expected_sql"].upper()
    expected_tables = {t.upper() for t in case["expected_tables"]}
    expected_fields = {f.upper() for f in case["expected_fields"]}

    # 调用 SQL 生成 chain
    try:
        res = sql_chain.invoke({
            "schema": schema,
            "question": question,
            "knowledge": ""
        })
        # ⭐ 修改：拆成两个变量
        # generated_sql_raw   → 保留原始大小写，用来执行（Doris 大小写敏感）
        # generated_sql_upper → 全部大写，只用来对比字段和表名
        generated_sql_raw   = clean_sql(res.content)
        generated_sql_upper = generated_sql_raw.upper()

    except Exception as e:
        print(f"  ⚠️ SQL生成报错: {str(e)}")  # ← 加这一行
        return {
            "id":           case["id"],
            "question":     question,
            "status":       "生成失败",
            "error":        str(e),
            "table_match":  False,
            "field_match":  False,
            "executable":   False,
            "pass":         False
        }
    print(f"  生成SQL: {generated_sql_raw}")
    print(f"  提取到的表名: {extract_tables(generated_sql_upper)}")
    print(f"  期望的表名:   {expected_tables}")
    print(f"  提取到的字段: {extract_fields(generated_sql_upper)}")
    print(f"  期望的字段:   {expected_fields}")

    # 检查1：表名是否正确（用大写版本对比）
    generated_tables = extract_tables(generated_sql_upper)
    table_match = expected_tables.issubset(generated_tables)

    # 检查2：关键字段是否都用到了（用大写版本对比）
    generated_fields = extract_fields(generated_sql_upper)
    field_match = expected_fields.issubset(generated_fields)

    # ⭐ 修改：检查3 用原始SQL执行，不用大写版本
    executable = False
    exec_error = None
    try:
        _doris_client.query(generated_sql_raw.rstrip(';'))
        executable = True
    except Exception as e:
        exec_error = str(e)

    return {
        "id":            case["id"],
        "question":      question,
        "generated_sql": generated_sql_raw,    # ⭐ 修改：保存原始SQL
        "expected_sql":  case["expected_sql"],  # ⭐ 修改：期望SQL也保存原始版本
        "table_match":   table_match,
        "field_match":   field_match,
        "executable":    executable,
        "exec_error":    exec_error,
        "pass":          table_match and field_match and executable
    }


# =========================================================
# 主评估流程
# =========================================================

def run_evaluation(test_file="test_cases.json"):

    # 加载测试集
    with open(test_file, "r", encoding="utf-8") as f:
        test_cases = json.load(f)

    # 获取数据库结构（含表注释和字段注释）
    schema = _doris_client.load_schema_text()

    results = []
    print(f"开始评估，共 {len(test_cases)} 条用例...\n")

    for case in test_cases:
        print(f"评估第 {case['id']} 条：{case['question']}")
        result = evaluate_single(case, schema)
        results.append(result)

        status = "✅ 通过" if result["pass"] else "❌ 失败"
        print(f"  {status} | 表名:{result['table_match']} | 字段:{result['field_match']} | 可执行:{result['executable']}")
        if result.get("exec_error"):
            print(f"  执行错误: {result['exec_error'][:80]}")

    # 统计结果
    total    = len(results)
    passed   = sum(1 for r in results if r["pass"])
    table_ok = sum(1 for r in results if r["table_match"])
    field_ok = sum(1 for r in results if r["field_match"])
    exec_ok  = sum(1 for r in results if r["executable"])

    print("\n" + "=" * 50)
    print(f"📊 评估报告")
    print(f"=" * 50)
    print(f"总用例数:     {total}")
    print(f"完全通过:     {passed}/{total}  ({passed/total*100:.1f}%)")
    print(f"表名正确:     {table_ok}/{total}  ({table_ok/total*100:.1f}%)")
    print(f"字段正确:     {field_ok}/{total}  ({field_ok/total*100:.1f}%)")
    print(f"SQL可执行:    {exec_ok}/{total}  ({exec_ok/total*100:.1f}%)")
    print(f"=" * 50)

    # 打印失败的用例，方便分析
    failed = [r for r in results if not r["pass"]]
    if failed:
        print(f"\n❌ 失败用例详情：")
        for r in failed:
            print(f"\n  [{r['id']}] {r['question']}")
            print(f"  生成SQL: {r.get('generated_sql', 'N/A')[:100]}")
            print(f"  期望SQL: {r.get('expected_sql', 'N/A')[:100]}")

    # 保存完整结果到文件
    with open("eval_result.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n完整结果已保存到 eval_result.json")

    return passed / total


if __name__ == "__main__":
    accuracy = run_evaluation()
    print(f"\n最终准确率: {accuracy*100:.1f}%")