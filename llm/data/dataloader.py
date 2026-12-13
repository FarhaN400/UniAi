from torch.utils.data import DataLoader, Dataset


def create_dataloader(dataset: Dataset, batch_size: int = 4, shuffle: bool = True,
                      drop_last: bool = True, num_workers: int = 0) -> DataLoader:
    """Pass each split's dataset explicitly, with shuffle disabled for validation."""
    return DataLoader(dataset, batch_size=batch_size, shuffle=shuffle,
                      drop_last=drop_last, num_workers=num_workers)
