API_CONFIGS = {
    'xiaoai': {
        'base_url': 'https://xiaoai.plus/v1',
        'api_key': 'your-xiaoai-api-key-here'
    },
    'openai': {
        'base_url': 'https://api.openai.com/v1',
        'api_key': 'your-openai-api-key-here'
    }
}
def get_api_config(api_name: str):
    return API_CONFIGS.get(api_name, None)

