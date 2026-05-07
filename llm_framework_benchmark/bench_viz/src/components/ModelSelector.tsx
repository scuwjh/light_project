import React from 'react'
import { Menu, Spin } from 'antd'
import type { MenuProps } from 'antd'

interface ModelSelectorProps {
    loading: boolean
    modelGroups: Map<string, unknown[]>
    selectedModel: string | null
    onModelSelect: (key: string) => void
}

export const ModelSelector: React.FC<ModelSelectorProps> = ({
    loading,
    modelGroups,
    selectedModel,
    onModelSelect,
}) => {
    const menuItems: MenuProps['items'] = Array.from(modelGroups.keys()).map(
        (modelName) => ({
            key: modelName,
            label: modelName,
        }),
    )

    if (loading) {
        return <Spin className="m-4" />
    }

    return (
        <Menu
            mode="inline"
            style={{ height: '100%', borderRight: 0 }}
            items={menuItems}
            selectedKeys={selectedModel ? [selectedModel] : []}
            onSelect={({ key }) => onModelSelect(key)}
        />
    )
}
