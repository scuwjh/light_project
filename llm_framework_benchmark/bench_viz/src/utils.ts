// Utility functions for benchmark data processing

export interface ExperimentInfo {
    fullName: string
    framework: string
    modelName: string
    outputLen: number
    inputLen: number
    concurrency: number
}

export interface BenchmarkResult {
    config: {
        name: string
        [key: string]: any
    }
    avg_latency: number
    p50_latency: number
    p90_latency: number
    p99_latency: number
    throughput: number
    time_to_first_token: number
}

export interface BenchmarkData {
    metadata: {
        model: string
        base_url: string
        input_len: number
        output_len: number
        num_iters: number
    }
    results: BenchmarkResult[]
}

/**
 * Parse experiment name (directory name) to extract model and parameters
 * Format: I{inputLen}_M{maxSeq}_C{concurrency} or C{concurrency}
 * Note: M in directory name corresponds to outputLen (content_length in JSON)
 */
export function parseExperimentName(name: string, framework: string): ExperimentInfo | null {
    const fullMatch = name.match(/^I(\d+)_M(\d+)_C(\d+)$/)
    if (fullMatch) {
        return {
            fullName: name,
            framework,
            modelName: '',
            outputLen: parseInt(fullMatch[2]),
            inputLen: parseInt(fullMatch[1]),
            concurrency: parseInt(fullMatch[3]),
        }
    }
    const concurrencyOnly = name.match(/^C(\d+)$/)
    if (concurrencyOnly) {
        return {
            fullName: name,
            framework,
            modelName: '',
            outputLen: 0,
            inputLen: 0,
            concurrency: parseInt(concurrencyOnly[1]),
        }
    }
    return null
}

/**
 * Parse input/output length from experiment directory name
 * Returns [inputLen, outputLen] based on the format I{input}_M{output}_C{concurrency} or C{concurrency}
 */
export function parseExperimentParams(name: string): { inputLen: number; outputLen: number; concurrency: number } | null {
    const fullMatch = name.match(/^I(\d+)_M(\d+)_C(\d+)$/)
    if (fullMatch) {
        return {
            inputLen: parseInt(fullMatch[1]),
            outputLen: parseInt(fullMatch[2]),
            concurrency: parseInt(fullMatch[3]),
        }
    }
    const concurrencyOnly = name.match(/^C(\d+)$/)
    if (concurrencyOnly) {
        return {
            inputLen: 0,
            outputLen: 0,
            concurrency: parseInt(concurrencyOnly[1]),
        }
    }
    return null
}

/**
 * Load benchmark data for a specific experiment and benchmark type
 * Path: /data/{framework}/{modelName}/{experimentName}/{benchmarkType}.json
 */
export async function loadBenchmarkData(
    framework: string,
    modelName: string,
    experimentName: string,
    benchmarkType: string,
): Promise<BenchmarkData | null> {
    try {
        const response = await fetch(
            `/data/${framework}/${modelName}/${experimentName}/${benchmarkType}.json`,
        )
        if (!response.ok) return null
        return await response.json()
    } catch (error) {
        console.error(
            `Failed to load ${benchmarkType} for ${framework}/${modelName}/${experimentName}`,
            error,
        )
        return null
    }
}

interface ModelsJson {
    [framework: string]: {
        [modelName: string]: string[]
    }
}

/**
 * Load models and experiments from the static models.json file
 */
export async function loadModelsConfig(): Promise<ModelsJson> {
    try {
        const response = await fetch('/models.json')
        if (!response.ok) return {}
        return await response.json()
    } catch {
        return {}
    }
}

/**
 * Get list of frameworks and their models from the static models.json file
 */
export async function scanFrameworks(): Promise<Map<string, string[]>> {
    const config = await loadModelsConfig()
    const frameworkMap = new Map<string, string[]>()

    Object.keys(config).forEach(framework => {
        const models = Object.keys(config[framework])
        frameworkMap.set(framework, models)
    })

    return frameworkMap
}

/**
 * Get list of model names from the static models.json file
 */
export async function scanModelNames(): Promise<string[]> {
    const config = await loadModelsConfig()
    const allModels = new Set<string>()

    Object.values(config).forEach(frameworkModels => {
        Object.keys(frameworkModels).forEach(model => allModels.add(model))
    })

    return Array.from(allModels)
}

/**
 * Get list of experiments for a specific framework and model from the static models.json file
 */
export async function scanExperimentsForModel(framework: string, modelName: string): Promise<string[]> {
    const config = await loadModelsConfig()
    return config[framework]?.[modelName] || []
}
