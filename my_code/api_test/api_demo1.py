# api_demo1.py

# 导入 get_api_config 函数
from api import get_api_config
# from api import API_CONFIGS

# print(API_CONFIGS['xiaoai'])

def main():
    # 调用 get_api_config 函数，获取 'xiaoai' API 的配置信息
    api_config = get_api_config('xiaoai')

    # 如果找到了配置，打印出来
    if api_config:
        print("API 配置:")
        print(f"Base URL: {api_config['base_url']} | API Key: {api_config['api_key']}")
    else:
        print("未找到对应的 API 配置。")


if __name__ == "__main__":
    main()

