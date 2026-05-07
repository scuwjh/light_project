#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
基于节点等待队列数量的智能节点选择器
支持缓存机制，每5秒更新一次节点负载信息
"""

import time
import requests
import subprocess
import re
import threading
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging

@dataclass
class NodeMetrics:
    """节点指标数据类"""
    url: str
    model_name: str
    num_requests_running: float = 0.0
    num_requests_swapped: float = 0.0
    num_requests_waiting: float = 0.0
    last_update: float = 0.0
    is_available: bool = True
    error_message: str = ""

class NodeSelector:
    """智能节点选择器"""
    
    def __init__(self, cache_duration: int = 5):
        """
        初始化节点选择器
        
        Args:
            cache_duration: 缓存持续时间（秒），默认5秒
        """
        self.cache_duration = cache_duration
        self._metrics_cache: Dict[str, NodeMetrics] = {}
        self._cache_lock = threading.RLock()
        
    def get_node_metrics(self, url: str) -> Optional[NodeMetrics]:
        """
        获取单个节点的指标信息
        
        Args:
            url: 节点URL
            
        Returns:
            NodeMetrics对象或None
        """
        # 确保URL格式正确
        if not url.startswith('http'):
            url = f'http://{url}'
        
        # 构建metrics URL
        if url.endswith('/v1'):
            base_url = url[:-3]  # 移除 '/v1'
        else:
            base_url = url
            
        metrics_url = f"{base_url}/metrics"
        
        try:
            cmd = f'curl -s {metrics_url} | grep num_requests | grep model_name'
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
            
            if result.returncode != 0:
                logging.warning(f"获取节点 {url} 的metrics失败: {result.stderr}")
                return NodeMetrics(
                    url=url,
                    model_name="",
                    is_available=False,
                    error_message=f"Curl failed: {result.stderr}",
                    last_update=time.time()
                )
            
            # 解析metrics输出
            metrics_data = self._parse_metrics_output(result.stdout)
            if not metrics_data:
                return NodeMetrics(
                    url=url,
                    model_name="",
                    is_available=False,
                    error_message="No metrics data found",
                    last_update=time.time()
                )
                
            return NodeMetrics(
                url=url,
                model_name=metrics_data['model_name'],
                num_requests_running=metrics_data.get('running', 0.0),
                num_requests_swapped=metrics_data.get('swapped', 0.0), 
                num_requests_waiting=metrics_data.get('waiting', 0.0),
                is_available=True,
                last_update=time.time()
            )
            
        except subprocess.TimeoutExpired:
            logging.warning(f"获取节点 {url} 的metrics超时")
            return NodeMetrics(
                url=url,
                model_name="",
                is_available=False,
                error_message="Request timeout",
                last_update=time.time()
            )
        except Exception as e:
            logging.error(f"获取节点 {url} 的metrics时发生错误: {e}")
            return NodeMetrics(
                url=url,
                model_name="",
                is_available=False,
                error_message=str(e),
                last_update=time.time()
            )
    
    def _parse_metrics_output(self, output: str) -> Optional[Dict]:
        """
        解析metrics输出
        
        Args:
            output: curl命令的输出
            
        Returns:
            解析后的metrics字典
        """
        try:
            lines = output.strip().split('\n')
            if not lines or not lines[0].strip():
                return None
                
            metrics = {}
            model_name = ""
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                    
                # 解析格式：vllm:num_requests_running{model_name="/path/to/model"} 8.0
                if 'num_requests_running' in line:
                    match = re.search(r'model_name="([^"]+)"\}\s+([\d.]+)', line)
                    if match:
                        model_name = match.group(1)
                        metrics['running'] = float(match.group(2))
                        
                elif 'num_requests_swapped' in line:
                    match = re.search(r'model_name="([^"]+)"\}\s+([\d.]+)', line)
                    if match:
                        metrics['swapped'] = float(match.group(2))
                        
                elif 'num_requests_waiting' in line:
                    match = re.search(r'model_name="([^"]+)"\}\s+([\d.]+)', line)
                    if match:
                        metrics['waiting'] = float(match.group(2))
            
            if model_name:
                metrics['model_name'] = model_name
                return metrics
                
            return None
            
        except Exception as e:
            logging.error(f"解析metrics输出时发生错误: {e}")
            return None
    
    def get_cached_metrics(self, url: str) -> Optional[NodeMetrics]:
        """
        获取缓存的节点指标，如果缓存过期则更新
        
        Args:
            url: 节点URL
            
        Returns:
            NodeMetrics对象或None
        """
        current_time = time.time()
        
        with self._cache_lock:
            # 检查缓存是否存在且未过期
            if url in self._metrics_cache:
                cached_metrics = self._metrics_cache[url]
                if current_time - cached_metrics.last_update < self.cache_duration:
                    return cached_metrics
            
            # 缓存不存在或已过期，获取新的metrics
            new_metrics = self.get_node_metrics(url)
            if new_metrics:
                self._metrics_cache[url] = new_metrics
                return new_metrics
                
            # 如果获取失败，返回旧的缓存（如果存在）
            return self._metrics_cache.get(url)
    
    def get_all_metrics(self, urls: List[str], max_workers: int = 10) -> Dict[str, NodeMetrics]:
        """
        并发获取所有节点的指标信息
        
        Args:
            urls: 节点URL列表
            max_workers: 最大并发数
            
        Returns:
            URL到NodeMetrics的字典
        """
        results = {}
        
        # 使用线程池并发获取metrics
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务
            future_to_url = {
                executor.submit(self.get_cached_metrics, url): url 
                for url in urls
            }
            
            # 收集结果
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    metrics = future.result(timeout=15)  # 15秒超时
                    if metrics:
                        results[url] = metrics
                    else:
                        logging.warning(f"无法获取节点 {url} 的metrics")
                except Exception as e:
                    logging.error(f"获取节点 {url} 的metrics时发生异常: {e}")
        
        return results
    
    def select_best_node(self, urls: List[str], strategy: str = "min_waiting") -> Optional[str]:
        """
        根据策略选择最佳节点
        
        Args:
            urls: 候选节点URL列表
            strategy: 选择策略
                - "min_waiting": 选择等待队列最短的节点（默认）
                - "min_total": 选择总请求数最少的节点
                - "min_load": 选择负载最低的节点（running + waiting）
                
        Returns:
            最佳节点的URL，如果没有可用节点则返回None
        """
        if not urls:
            logging.warning("URL列表为空")
            return None
            
        # 获取所有节点的metrics
        all_metrics = self.get_all_metrics(urls)
        
        if not all_metrics:
            logging.warning("没有可用的节点metrics")
            return None
        
        # 过滤出可用的节点
        available_nodes = {
            url: metrics for url, metrics in all_metrics.items() 
            if metrics.is_available
        }
        
        if not available_nodes:
            logging.warning("没有可用的节点")
            return None
        
        # 根据策略选择最佳节点
        if strategy == "min_waiting":
            best_url = min(available_nodes.keys(), 
                          key=lambda url: available_nodes[url].num_requests_waiting)
        elif strategy == "min_total":
            best_url = min(available_nodes.keys(),
                          key=lambda url: (available_nodes[url].num_requests_running + 
                                         available_nodes[url].num_requests_waiting + 
                                         available_nodes[url].num_requests_swapped))
        elif strategy == "min_load":
            best_url = min(available_nodes.keys(),
                          key=lambda url: (available_nodes[url].num_requests_running + 
                                         available_nodes[url].num_requests_waiting))
        else:
            logging.error(f"未知的选择策略: {strategy}")
            return None
        
        best_metrics = available_nodes[best_url]
        logging.debug(f"选择节点: {best_url}, waiting: {best_metrics.num_requests_waiting}, "
                   f"running: {best_metrics.num_requests_running}, "
                   f"swapped: {best_metrics.num_requests_swapped}")
        
        return best_url
    
    def get_node_load_info(self, urls: List[str]) -> List[Tuple[str, Dict]]:
        """
        获取所有节点的负载信息，用于调试和监控
        
        Args:
            urls: 节点URL列表
            
        Returns:
            (URL, 负载信息字典)的列表
        """
        all_metrics = self.get_all_metrics(urls)
        
        load_info = []
        for url in urls:
            if url in all_metrics:
                metrics = all_metrics[url]
                info = {
                    "url": url,
                    "model_name": metrics.model_name,
                    "running": metrics.num_requests_running,
                    "waiting": metrics.num_requests_waiting,
                    "swapped": metrics.num_requests_swapped,
                    "total_load": metrics.num_requests_running + metrics.num_requests_waiting,
                    "is_available": metrics.is_available,
                    "last_update": metrics.last_update,
                    "error_message": metrics.error_message
                }
            else:
                info = {
                    "url": url,
                    "model_name": "",
                    "running": 0,
                    "waiting": 0,
                    "swapped": 0,
                    "total_load": 0,
                    "is_available": False,
                    "last_update": 0,
                    "error_message": "No metrics available"
                }
            
            load_info.append((url, info))
        
        return load_info

# 全局节点选择器实例
_global_selector = NodeSelector()

def select_idle_node(urls: List[str], strategy: str = "min_waiting") -> Optional[str]:
    """
    选择最闲置的节点（便捷函数）
    
    Args:
        urls: 候选节点URL列表
        strategy: 选择策略，默认为"min_waiting"
        
    Returns:
        最佳节点的URL
    """
    return _global_selector.select_best_node(urls, strategy)

def get_nodes_load_info(urls: List[str]) -> List[Tuple[str, Dict]]:
    """
    获取节点负载信息（便捷函数）
    
    Args:
        urls: 节点URL列表
        
    Returns:
        节点负载信息列表
    """
    return _global_selector.get_node_load_info(urls)

def print_nodes_status(urls: List[str]):
    """
    打印所有节点的状态信息
    
    Args:
        urls: 节点URL列表
    """
    load_info = get_nodes_load_info(urls)
    
    print("\n" + "="*80)
    print("节点负载状态")
    print("="*80)
    print(f"{'URL':<40} {'Status':<10} {'Waiting':<8} {'Running':<8} {'Swapped':<8} {'Total':<8}")
    print("-"*80)
    
    for url, info in load_info:
        status = "可用" if info["is_available"] else "不可用"
        print(f"{url:<40} {status:<10} {info['waiting']:<8.0f} {info['running']:<8.0f} "
              f"{info['swapped']:<8.0f} {info['total_load']:<8.0f}")
        
        if not info["is_available"] and info["error_message"]:
            print(f"  错误: {info['error_message']}")
    
    print("="*80)

if __name__ == "__main__":
    # 测试代码
    test_urls = [
        "http://127.0.0.1:8000/v1",
        "http://127.0.0.1:8001/v1",
        "http://127.0.0.1:8002/v1"
    ]
    
    print("测试节点选择器...")
    
    # 打印节点状态
    print_nodes_status(test_urls)
    
    # 选择最佳节点
    best_node = select_idle_node(test_urls)
    if best_node:
        print(f"\n选择的最佳节点: {best_node}")
    else:
        print("\n没有可用的节点")
