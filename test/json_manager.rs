
use serde_json::Value;
use std::{collections::HashMap, fs, path::{Path, PathBuf}, sync::RwLock};

pub struct JsonManager {
    data: RwLock<HashMap<String, Value>>,
    paths: RwLock<HashMap<String, PathBuf>>,
}

impl JsonManager {
    pub fn new() -> Self {
        Self {
            data: RwLock::new(HashMap::new()),
            paths: RwLock::new(HashMap::new()),
        }
    }

    // 加载 JSON 文件
    pub fn load(&self, name: &str, path: impl AsRef<Path>) -> Result<(), Box<dyn std::error::Error>> {
        let path = path.as_ref().to_path_buf();
        let content = fs::read_to_string(&path)?;
        let value: Value = serde_json::from_str(&content)?;

        self.data.write().unwrap().insert(name.to_string(), value);
        self.paths.write().unwrap().insert(name.to_string(), path);
        Ok(())
    }

    // 获取完整 JSON
    pub fn get_all(&self, name: &str) -> Option<Value> {
        self.data.read().unwrap().get(name).cloned()
    }

    // 获取指定字段
    pub fn get(&self, name: &str, key: &str) -> Option<Value> {
        self.data.read().unwrap().get(name)?.get(key).cloned()
    }

    // 获取嵌套字段，例如 "database.host"
    pub fn get_path(&self, name: &str, key: &str) -> Option<Value> {
        let data = self.data.read().unwrap();
        let mut value = data.get(name)?;

        for part in key.split('.') {
            value = value.get(part)?;
        }

        Some(value.clone())
    }

    // 修改指定字段
    pub fn set(&self, name: &str, key: &str, value: Value) -> bool {
        let mut data = self.data.write().unwrap();

        if let Some(json) = data.get_mut(name) {
            json[key] = value;
            true
        } else {
            false
        }
    }

    // 修改嵌套字段
    pub fn set_path(&self, name: &str, key: &str, value: Value) -> bool {
        let mut data = self.data.write().unwrap();

        let Some(mut current) = data.get_mut(name) else {
            return false;
        };

        let mut parts = key.split('.').peekable();

        while let Some(part) = parts.next() {
            if parts.peek().is_none() {
                current[part] = value;
                return true;
            }

            let Some(next) = current.get_mut(part) else {
                return false;
            };

            current = next;
        }

        false
    }

    // 删除指定字段
    pub fn remove(&self, name: &str, key: &str) -> Option<Value> {
        let mut data = self.data.write().unwrap();
        data.get_mut(name)?.as_object_mut()?.remove(key)
    }

    // 检查 JSON 是否已加载
    pub fn contains(&self, name: &str) -> bool {
        self.data.read().unwrap().contains_key(name)
    }

    // 获取已加载的 JSON 数量
    pub fn len(&self) -> usize {
        self.data.read().unwrap().len()
    }

    // 检查是否为空
    pub fn is_empty(&self) -> bool {
        self.data.read().unwrap().is_empty()
    }

    // 卸载 JSON
    pub fn unload(&self, name: &str) -> bool {
        let removed = self.data.write().unwrap().remove(name).is_some();
        self.paths.write().unwrap().remove(name);
        removed
    }

    // 重新加载 JSON
    pub fn reload(&self, name: &str) -> Result<(), Box<dyn std::error::Error>> {
        let path = self.paths.read().unwrap().get(name).cloned()
            .ok_or("JSON file path not found")?;

        self.load(name, path)
    }

    // 保存指定 JSON 到原文件
    pub fn save(&self, name: &str) -> Result<(), Box<dyn std::error::Error>> {
        let path = self.paths.read().unwrap().get(name).cloned()
            .ok_or("JSON file path not found")?;

        let data = self.data.read().unwrap();
        let json = data.get(name).ok_or("JSON not loaded")?;

        let content = serde_json::to_string_pretty(json)?;
        fs::write(path, content)?;

        Ok(())
    }

    // 保存所有 JSON
    pub fn save_all(&self) -> Result<(), Box<dyn std::error::Error>> {
        let names: Vec<String> = self.paths.read().unwrap().keys().cloned().collect();

        for name in names {
            self.save(&name)?;
        }

        Ok(())
    }

    // 清空所有 JSON
    pub fn clear(&self) {
        self.data.write().unwrap().clear();
        self.paths.write().unwrap().clear();
    }
}

impl Default for JsonManager {
    fn default() -> Self {
        Self::new()
    }
}
